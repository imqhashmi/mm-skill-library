"""
ManaMind case study - Skill Library prototype
==============================================
Zero-dependency core (only pypdf, to read the manual PDFs). Parts:

  1. SKILL_DB - the library as DATA: four behaviours (combat, trade, quest,
     stealth), three procedural variants each (twelve skills). A skill is an
     EFSM: states + transitions, each an arc  [ event . guard . action ].

  2. Manuals are loaded from PDF (the game handbooks). Matching reads the
     extracted text - the matcher sees the real document, not a curated string.

  3. rank_skills(task, context, skill_db) - the matcher. fit = coverage of the
     skill's OWN procedure vocabulary (derived from its transitions, lightly
     stemmed so it is robust to plural/verb-form variation in real prose)
     against the manual; intent = task<->intent similarity. Graded, no hard
     gate - a transparent stand-in for a learned matcher.

  4. DMC demo (run this file): Discovery -> Matching/ranking -> Composition,
     per game, from the PDF manuals.
"""
from __future__ import annotations
import math, hashlib, re, os

# --------------------------------------------------------------------------
# Manuals: load from the game handbook PDFs.
# --------------------------------------------------------------------------
MANUAL_FILES = {
    "Skyrim": r"C:\Users\Imran\Desktop\ManaMind\Manual_Skyrim.pdf",
    "KCD":    r"C:\Users\Imran\Desktop\ManaMind\Manual_KCD.pdf",
}

def _resolve(path):
    """Find the PDF: the configured absolute path, else the same filename next
    to this script, its parent, the CWD, or $MANAMIND_DIR (for portability)."""
    cands = [path]
    base = re.split(r'[\\/]', path)[-1]   # basename for both Windows and POSIX paths
    here = os.path.dirname(os.path.abspath(__file__))
    cands += [os.path.join(os.environ.get("MANAMIND_DIR",""), base) if os.environ.get("MANAMIND_DIR") else "",
              os.path.join(here, base), os.path.join(os.path.dirname(here), base),
              os.path.join(os.getcwd(), base)]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    raise FileNotFoundError(f"Manual not found: {path} (also looked next to the script)")

def load_manual(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ImportError("Reading manuals needs pypdf - install with:  pip install pypdf")
    reader = PdfReader(_resolve(path))
    return " ".join((page.extract_text() or "") for page in reader.pages)

def load_manuals(files=MANUAL_FILES):
    return {game: load_manual(p) for game, p in files.items()}

# --------------------------------------------------------------------------
# Skill library. transition = (from, event, guard, action, to); "--" = empty guard.
# --------------------------------------------------------------------------
def S(behaviour, intent, requires, states, transitions, prov, params=()):
    return {"behaviour": behaviour, "intent": intent, "requires": requires,
            "params": list(params), "states": states, "initial": states[0],
            "success": states[-2], "fail": states[-1], "transitions": transitions,
            "provenance": prov}

SKILL_DB = {
 "Trade-Shop": S("trade","buy an item from a vendor at a fixed price","vendor menu",
   ["ShopOpen","ItemSelected","Paid","Failed"],
   [("ShopOpen","near_vendor","--","use_ui(open,shop)","ShopOpen"),
    ("ShopOpen","shop_ready","item_available","use_ui(select,item)","ItemSelected"),
    ("ItemSelected","price_shown","gold>=price","buy(item)","Paid"),
    ("ItemSelected","timeout","attempts<max","reopen_shop()","ShopOpen"),
    ("ItemSelected","insufficient_gold","--","abort()","Failed")],
   {"version":"1.2","succ":16,"att":18}, ["item"]),
 "Trade-Haggle": S("trade","buy an item from a vendor by negotiating the price","vendor + offer",
   ["ShopOpen","Offered","Countered","Settled","Failed"],
   [("ShopOpen","near_vendor","--","use_ui(open,shop)","ShopOpen"),
    ("ShopOpen","haggle_ready","reputation>=min","open_offer()","Offered"),
    ("Offered","counter_shown","--","read_counter()","Countered"),
    ("Countered","counter_read","counter<=budget","accept_deal(item)","Settled"),
    ("Countered","counter_read","counter>budget and patience>0","raise_offer()","Offered"),
    ("Countered","counter_read","patience<=0","walk_away()","Failed")],
   {"version":"1.1","succ":14,"att":17}, ["item"]),
 "Trade-Barter": S("trade","exchange goods for goods without money","exchange surface",
   ["ExchangeOpen","GoodsOffered","Matched","Failed"],
   [("ExchangeOpen","near_trader","--","use_ui(open,exchange)","ExchangeOpen"),
    ("ExchangeOpen","ready","have_tradeable","offer_goods()","GoodsOffered"),
    ("GoodsOffered","value_shown","give_value>=want_value","swap_goods()","Matched"),
    ("GoodsOffered","value_shown","give_value<want_value","add_goods()","GoodsOffered"),
    ("GoodsOffered","timeout","--","abort()","Failed")],
   {"version":"1.0","succ":5,"att":8}),
 "Combat-LockOn": S("combat","defeat a foe in real-time melee by locking on and blocking","melee + lock-on",
   ["Locked","Striking","Blocking","Won","Lost"],
   [("Locked","enemy_near","--","lock_on(enemy)","Locked"),
    ("Locked","in_range","stamina>0","power_strike()","Striking"),
    ("Striking","enemy_down","--","noop()","Won"),
    ("Striking","enemy_attacks","--","block()","Blocking"),
    ("Blocking","opening","stamina>0","power_strike()","Striking"),
    ("Striking","hit","hp<=0","noop()","Lost")],
   {"version":"1.3","succ":15,"att":19}),
 "Combat-HitAndFlee": S("combat","defeat a foe by striking then backing away to recover stamina","melee + stamina",
   ["Closing","Striking","Fleeing","Won","Lost"],
   [("Closing","enemy_near","stamina>0","close_in()","Closing"),
    ("Closing","in_range","stamina>0","strike()","Striking"),
    ("Striking","enemy_down","--","noop()","Won"),
    ("Striking","hit_landed","--","back_off()","Fleeing"),
    ("Fleeing","at_distance","stamina>0","close_in()","Closing"),
    ("Striking","hit","hp<=0","noop()","Lost")],
   {"version":"1.1","succ":11,"att":14}),
 "Combat-Ranged": S("combat","defeat a foe at range with a bow, repositioning to keep distance","ranged weapon",
   ["Aiming","Loosed","Repositioning","Won","Lost"],
   [("Aiming","enemy_visible","has_ammo","aim(enemy)","Aiming"),
    ("Aiming","steady","--","loose()","Loosed"),
    ("Loosed","enemy_down","--","noop()","Won"),
    ("Loosed","enemy_approaching","--","reposition()","Repositioning"),
    ("Repositioning","safe_distance","has_ammo","aim(enemy)","Aiming"),
    ("Loosed","hit","hp<=0","noop()","Lost")],
   {"version":"1.0","succ":7,"att":10}),
 "Quest-MarkerFollow": S("quest","complete a quest by following a map marker and fast-travelling","quest map",
   ["MarkerRead","Traveling","AtTarget","Done","Failed"],
   [("MarkerRead","quest_active","--","use_ui(open,quest_map)","MarkerRead"),
    ("MarkerRead","marker_shown","has_fast_travel","use_ui(fast_travel,marker)","Traveling"),
    ("Traveling","arrived","--","noop()","AtTarget"),
    ("AtTarget","objective_present","--","trigger_objective()","Done"),
    ("MarkerRead","no_marker","--","noop()","Failed")],
   {"version":"1.2","succ":13,"att":15}),
 "Quest-Investigate": S("quest","complete a quest by gathering clues and questioning NPCs through dialogue","dialogue",
   ["Gathering","Questioning","Concluded","Reported","Failed"],
   [("Gathering","quest_active","--","go_to(area)","Gathering"),
    ("Gathering","clue_found","clues<needed","collect_clue()","Gathering"),
    ("Gathering","gathered","clues>=needed","question(npc)","Questioning"),
    ("Questioning","npc_ready","--","use_ui(dialogue,ask)","Concluded"),
    ("Concluded","concluded","info>=needed","report()","Reported"),
    ("Gathering","timeout","--","noop()","Failed")],
   {"version":"1.0","succ":9,"att":12}),
 "Quest-Fetch": S("quest","complete a quest by collecting items and returning them","dialogue",
   ["Accepted","Collecting","Returning","Done","Failed"],
   [("Accepted","quest_offered","--","use_ui(dialogue,accept)","Accepted"),
    ("Accepted","ready","--","go_to(area)","Collecting"),
    ("Collecting","item_found","have<need","pickup()","Collecting"),
    ("Collecting","done","have>=need","go_to(giver)","Returning"),
    ("Returning","at_giver","--","use_ui(dialogue,hand_in)","Done"),
    ("Collecting","timeout","--","noop()","Failed")],
   {"version":"1.0","succ":8,"att":11}),
 "Stealth-SneakPick": S("stealth","sneak in unseen and loot a locked container by picking the lock","lockpick",
   ["Sneaking","AtLock","Picking","Looted","Caught"],
   [("Sneaking","target_seen","detection<thr","crouch_move(lock)","Sneaking"),
    ("Sneaking","at_lock","detection<thr","noop()","AtLock"),
    ("AtLock","lock_present","has_lockpick","use_ui(open,lockpick)","Picking"),
    ("Picking","pick_success","--","loot()","Looted"),
    ("Picking","pick_break","lockpicks>0","use_ui(open,lockpick)","Picking"),
    ("Picking","seen","detection>=thr","noop()","Caught")],
   {"version":"1.4","succ":18,"att":21}),
 "Stealth-Pickpocket": S("stealth","lift an item from an unaware mark by pickpocketing","pickpocket",
   ["Approaching","Lifting","SlippedAway","Caught"],
   [("Approaching","mark_seen","detection<thr","sneak_to(mark)","Approaching"),
    ("Approaching","behind_mark","detection<thr","use_ui(open,pickpocket)","Lifting"),
    ("Lifting","pocket_shown","detection<thr","take_item()","SlippedAway"),
    ("Lifting","seen","detection>=thr","noop()","Caught")],
   {"version":"1.0","succ":7,"att":11}),
 "Stealth-Distract": S("stealth","slip past a guard by throwing a lure to distract them","throwable",
   ["Positioned","LureThrown","GuardMoved","Slipped","Caught"],
   [("Positioned","guard_blocking","detection<thr","move_to(cover)","Positioned"),
    ("Positioned","ready","has_lure","throw_lure(spot)","LureThrown"),
    ("LureThrown","guard_investigates","--","wait()","GuardMoved"),
    ("GuardMoved","path_clear","detection<thr","move_past()","Slipped"),
    ("Positioned","seen","detection>=thr","noop()","Caught")],
   {"version":"1.0","succ":6,"att":10}),
}

# --------------------------------------------------------------------------
# Tokenisation + light stemming (robust to plural/verb-form variation in prose)
# --------------------------------------------------------------------------
_STOP = {"the","a","an","to","of","and","or","by","in","on","at","with","for","--","you","your"}
_MECH = {"near","ready","shown","timeout","attempts","max","thr","hp","ammo","need","have",
         "info","needed","value","down","hit","present","arrived","active","found","gathered",
         "concluded","seen","break","success","noop","abort","item","enemy","mark","npc","spot",
         "area","giver","cover","dir","goes","range","opening","is","tradeable","good","min"}
def _stem(t):
    for suf in ("ing","ed","es","s"):
        if t.endswith(suf) and len(t) - len(suf) >= 3:
            return t[:-len(suf)]
    return t
def _tokens(text):
    return [_stem(t) for t in re.split(r"[^a-z0-9]+", text.lower()) if t and t not in _STOP]

def proc_tokens(sk):
    """The skill's procedure vocabulary: tokens from its events, guards and action verbs."""
    toks = []
    for (_f, ev, gd, ac, _t) in sk["transitions"]:
        toks += _tokens(ev) + _tokens(gd) + _tokens(re.sub(r"\(.*?\)", " ", ac))
    return sorted({t for t in toks if t not in _MECH and not t.isdigit()})

def signature_tokens(sk):
    """The skill's signature for matching: its procedure vocabulary PLUS its
    one-line goal words. Both are intrinsic to the skill (authored to describe
    what it does, not to match any manual), so matching stays principled."""
    toks = set(proc_tokens(sk)) | {t for t in _tokens(sk["intent"]) if t not in _MECH}
    return sorted(toks)

# deterministic mocked embedding (task<->intent term only)
_DIM = 96
def _vec(tokens):
    v = [0.0]*_DIM
    for t in tokens:
        v[int(hashlib.md5(t.encode()).hexdigest(),16) % _DIM] += 1.0
    n = math.sqrt(sum(x*x for x in v)) or 1.0
    return [x/n for x in v]
def _cos(a,b): return max(0.0, min(1.0, sum(x*y for x,y in zip(a,b))))

def rank_skills(task, context, skill_db, *, top_k=5, w_fit=0.65, w_intent=0.35):
    """Rank skills for a task given the target game's manual text.
    fit    - coverage: fraction of the skill's signature (procedure vocabulary +
             goal words, stemmed) the manual describes. Derived, graded, no gate.
    intent - cosine(task, skill intent)."""
    manual_set = set(_tokens(context.get("manual","")))
    task_vec = _vec(_tokens(task))
    ranked = []
    for sid, sk in skill_db.items():
        sig = signature_tokens(sk)
        hits = [t for t in sig if t in manual_set]
        fit = len(hits)/len(sig) if sig else 0.0
        intent = _cos(task_vec, _vec(_tokens(sk["intent"])))
        score = round(w_fit*fit + w_intent*intent, 3)
        ranked.append((sid, score, f"fit {fit:.2f} ({len(hits)}/{len(sig)}) | intent {intent:.2f}"))
    ranked.sort(key=lambda r: r[1], reverse=True)
    return ranked[:top_k]

# --------------------------------------------------------------------------
# DMC: Discovery -> Matching/ranking -> Composition
# --------------------------------------------------------------------------
TASKS = {"quest":"complete a quest","stealth":"sneak in and loot a chest",
         "combat":"defeat an enemy","trade":"trade with a merchant"}
COMPOSITE_ORDER = ["quest","stealth","combat","trade"]

def discover_and_rank(game, manual, skill_db=SKILL_DB):
    """Return {behaviour: ranked[(sid,score,why),...]} for the game's manual."""
    ctx = {"game":game, "manual":manual}
    out = {}
    for beh, task in TASKS.items():
        ranked = [(s,sc,w) for (s,sc,w) in rank_skills(task,ctx,skill_db,top_k=len(skill_db))
                  if skill_db[s]["behaviour"]==beh]
        out[beh] = ranked
    return out

if __name__ == "__main__":
    print("Loading manuals from PDF ...")
    manuals = load_manuals()
    for g,p in MANUAL_FILES.items():
        print(f"  {g:<7} <- {p}   ({len(manuals[g])} chars extracted)")

    for game in ("Skyrim","KCD"):
        ranks = discover_and_rank(game, manuals[game])
        chosen = {beh: r[0][0] for beh,r in ranks.items()}
        print(f"\n================  {game}  ================")
        print(" Matching / ranking (winner + runners-up):")
        for beh in COMPOSITE_ORDER:
            w = ranks[beh][0]; others = ", ".join(f"{s.split('-')[1]} {sc}" for s,sc,_ in ranks[beh][1:])
            print(f"   {beh:<8} -> {w[0]:<20} {w[1]:<6} [{w[2]}]   (vs {others})")
        unused = sorted({s for s in SKILL_DB} - set(chosen.values()))
        print(" Discovery: variants left unused (not the best fit for this game):")
        print("   " + ", ".join(unused))
        print(" Composition (raid the bandit camp):")
        print("   " + "  ->  ".join(chosen[b] for b in COMPOSITE_ORDER))
