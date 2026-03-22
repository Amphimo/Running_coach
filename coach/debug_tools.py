from .models import AUDIT_TYPE_MAP


def audit_training_plan(plan, goal_distance_km):
    workouts = plan["workouts"]
    total_distance = 0.0
    long_run_distance = 0.0

    type_counter = {
        "easy": 0,
        "interval": 0,
        "threshold": 0,
        "long_run": 0,
        "strength": 0,
    }

    for w in workouts:
        wtype = AUDIT_TYPE_MAP.get(w.get("type"), w.get("type"))
        dist = w.get("distance_km", 0) or 0
        total_distance += dist

        if wtype in type_counter:
            type_counter[wtype] += 1
        if wtype == "long_run":
            long_run_distance = max(long_run_distance, dist)

    print("\n===== TRAINING PLAN AUDIT =====")
    print(f"Goal distance: {goal_distance_km} km")
    print(f"Weekly distance: {round(total_distance, 2)} km")
    print("\nWorkout distribution:")
    for k, v in type_counter.items():
        print(f"{k}: {v}")
    print(f"\nLong run distance: {long_run_distance} km")

    warnings = []
    if goal_distance_km <= 10 and type_counter["interval"] == 0:
        warnings.append("Missing interval workout")
    if goal_distance_km >= 10 and type_counter["threshold"] == 0:
        warnings.append("Missing threshold workout")

    if total_distance > 0:
        long_ratio = long_run_distance / total_distance
        if long_ratio > 0.4:
            warnings.append("Long run too dominant (>40% weekly volume)")

    if goal_distance_km == 10 and long_run_distance > 18:
        warnings.append("Long run too long for 10k training")
    if goal_distance_km == 5 and long_run_distance > 15:
        warnings.append("Long run too long for 5k training")

    quality = type_counter["interval"] + type_counter["threshold"]
    if quality == 0:
        warnings.append("No quality workouts detected")

    if warnings:
        print("\nSTRUCTURE WARNINGS:")
        for w in warnings:
            print("-", w)
    else:
        print("\nStructure looks reasonable")
    print("================================\n")


def debug_plan_generation(goal, history, structure, volume):
    print("\n======= PLAN GENERATION DEBUG =======")
    print("\nGoal:")
    print(goal)
    print("\nHistory summary:")
    print(f"Longest run: {history.get('longest_run_km')}")
    print(f"Weekly km: {history.get('weekly_km')}")
    print("\nStructure template:")
    print(structure)
    print("\nVolume plan:")
    print(volume)
    print("\n=====================================\n")
