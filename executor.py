"""
Skill execution (simulated).
============================
We do not have the full project (no live game, no vision-language perception),
so this is a SIMULATION, not an agentic runtime. A thin executor steps a chosen
skill's EFSM against a scripted mock game that plays the role of the environment
step/observe API: perceive an event -> find the enabled transition (event matches,
guard holds) -> run the action (which updates state) -> advance, until success or
fail. No real game and no dependencies.

Its only job is to demonstrate that the RIGHT skills let an agent adopt the correct
behaviour for each game: the composite "raid the bandit camp" runs end-to-end in
BOTH games with different variants (transfer), recovers from a dropped event, and
updates success/attempt counts (learning). The counter-examples then show that
ill-fitted skills fail cleanly - the point being that skill choice is what matters.
"""
from skill_library import SKILL_DB, rank_skills

# Chosen variant per behaviour per game (from rank_skills; see demo in skill_library)
PLAN = ["quest", "stealth", "combat", "trade"]      # the composite, in order
CHOICE = {
 "Skyrim": {"quest":"Quest-MarkerFollow","stealth":"Stealth-SneakPick","combat":"Combat-LockOn","trade":"Trade-Shop"},
 "KCD":    {"quest":"Quest-Investigate", "stealth":"Stealth-SneakPick","combat":"Combat-HitAndFlee","trade":"Trade-Haggle"},
}

# Cooperative event scripts (happy path). None = a dropped event (tests recovery).
SCRIPTS = {
 "Skyrim": {
   "Quest-MarkerFollow": ["quest_active","marker_shown","arrived","objective_present"],
   "Stealth-SneakPick":  ["target_seen","at_lock","lock_present","pick_success"],
   "Combat-LockOn":      ["enemy_near","in_range","enemy_attacks","opening","enemy_down"],
   "Trade-Shop":         ["near_vendor","shop_ready",None,"shop_ready","price_shown"],   # drop -> recovery
 },
 "KCD": {
   "Quest-Investigate":  ["quest_active","clue_found","gathered","npc_ready","concluded"],
   "Stealth-SneakPick":  ["target_seen","at_lock","lock_present","pick_success"],
   "Combat-HitAndFlee":  ["enemy_near","in_range","hit_landed","at_distance","in_range","enemy_down"],
   "Trade-Haggle":       ["near_vendor","haggle_ready","counter_shown","counter_read","counter_shown","counter_read"],
 },
}

WORKING0 = dict(attempts=0, max=5, price=20, item_available=True, counter=35, budget=30,
                patience=3, min=5, has_fast_travel=True, clues=0, needed=1, info=0,
                thr=5, has_lockpick=True, lockpicks=3, stamina=5, hp=10, detection=0)

def apply_effect(action, st):
    a = action
    if "accept_deal" in a: st["gold"] -= st["counter"]; st["inventory"].append("item"); st["reputation"] += 1
    elif "buy" in a:       st["gold"] -= st["price"];   st["inventory"].append("item")
    elif "raise_offer" in a: st["counter"] -= 5; st["patience"] -= 1
    elif "reopen_shop" in a: st["attempts"] += 1
    elif "collect_clue" in a: st["clues"] += 1
    elif "dialogue,ask" in a: st["info"] += 1
    elif "loot" in a:      st["inventory"].append("loot")
    elif "lockpick" in a:  st["detection"] += 3        # picking a lock is noisy
    elif "block" in a:     st["hp"] -= 2               # chip damage taken through a block
    elif "strike" in a:    st["stamina"] -= 1
    elif "back_off" in a:  st["stamina"] = min(st["stamina"] + 2, 5)   # recover by backing away
    elif "power_strike" in a: st["stamina"] -= 1

def guard_holds(g, st):
    if g == "--": return True
    try: return bool(eval(g, {"__builtins__":{}}, st))
    except Exception: return False

def find_transition(skill, state, event, st):
    for (f, ev, gd, ac, to) in skill["transitions"]:
        if f == state and ev == event and guard_holds(gd, st):
            return (ac, to)
    return None

def run_skill(skill_id, script, agent, overrides=None):
    skill = SKILL_DB[skill_id]
    st = dict(agent); st.update(WORKING0)            # working vars reset; agent state shared
    if overrides: st.update(overrides)               # scenario-specific starting conditions
    state = skill["initial"]; chain = [state]; recovered = False
    i = 0; budget = len(script) + 4
    while state not in (skill["success"], skill["fail"]) and budget > 0:
        budget -= 1
        event = script[i] if i < len(script) else None
        i += 1
        if event is None:                            # dropped event -> recovery
            rec = find_transition(skill, state, "timeout", st)
            if rec:
                apply_effect(rec[0], st); chain.append(f"[timeout]->{rec[1]}"); state = rec[1]; recovered = True
            continue
        t = find_transition(skill, state, event, st)
        if t:
            apply_effect(t[0], st); chain.append(f"-{event}->{t[1]}"); state = t[1]
    outcome = "success" if state == skill["success"] else "fail"
    # learning: update provenance
    skill["provenance"]["att"] += 1
    if outcome == "success": skill["provenance"]["succ"] += 1
    # write shared agent state back
    for k in ("gold","reputation","inventory"): agent[k] = st[k]
    return outcome, chain, recovered

def run_composite(game):
    print(f"\n================  {game}: raid the bandit camp  ================")
    agent = {"gold":120, "reputation":10, "inventory":[]}
    for behaviour in PLAN:
        sid = CHOICE[game][behaviour]
        outcome, chain, recovered = run_skill(sid, SCRIPTS[game][sid], agent)
        mark = "OK " if outcome == "success" else "XX "
        rec = "  (recovered from dropped event)" if recovered else ""
        print(f"  {behaviour:<8} {sid:<20} {mark}{outcome}{rec}")
        print(f"      trace: {chain[0]} " + " ".join(chain[1:]))
    print(f"  -> agent state: gold={agent['gold']}, reputation={agent['reputation']}, "
          f"inventory={agent['inventory']}")

# Scenarios that should FAIL - the executor must reach a fail state cleanly, not crash.
# (label, game, skill_id, starting-condition overrides, event script)
FAILURES = [
 ("Trade-Shop: not enough gold",     "Skyrim", "Trade-Shop",
    {"gold":5},
    ["near_vendor","shop_ready","insufficient_gold"]),
 ("Trade-Haggle: patience runs out", "KCD", "Trade-Haggle",
    {"counter":45,"patience":2},
    ["near_vendor","haggle_ready","counter_shown","counter_read",
     "counter_shown","counter_read","counter_shown","counter_read"]),
 ("Stealth-SneakPick: detected",     "Skyrim", "Stealth-SneakPick",
    {},
    ["target_seen","at_lock","lock_present","pick_break","seen"]),
 ("Combat-LockOn: defeated",         "Skyrim", "Combat-LockOn",
    {"hp":4},
    ["enemy_near","in_range","enemy_attacks","opening","enemy_attacks","opening","hit"]),
]

def run_failure_cases():
    print("\n================  failure cases (should fail cleanly)  ================")
    for label, game, sid, ov, script in FAILURES:
        agent = {"gold":120, "reputation":10, "inventory":[]}
        outcome, chain, _ = run_skill(sid, script, agent, ov)
        end = SKILL_DB[sid]["fail"] if outcome == "fail" else SKILL_DB[sid]["success"]
        mark = "XX" if outcome == "fail" else "??"   # ?? would mean it did NOT fail as expected
        print(f"  {mark} {label:<34} -> {outcome.upper()} (reached {end})")
        print(f"      trace: {chain[0]} " + " ".join(chain[1:]))

if __name__ == "__main__":
    print("Composite executes end-to-end in both games; same shape, different variants.")
    for g in ("Skyrim","KCD"):
        run_composite(g)
    run_failure_cases()
    print("\nLearning (provenance updated by ALL runs above, successes and failures):")
    seen = []
    for g in ("Skyrim","KCD"):
        for b in PLAN:
            sid = CHOICE[g][b]
            if sid in seen: continue
            seen.append(sid)
            p = SKILL_DB[sid]["provenance"]
            print(f"  {sid:<20} succ/att = {p['succ']}/{p['att']}")
