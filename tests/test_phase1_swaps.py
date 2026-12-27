import itertools


def generate_swap_sequence(current, desired):
    slots = list(current)
    desired_items = list(desired)
    moves = []

    for target in range(len(desired_items)):
        desired_item = desired_items[target]
        occupant = slots[target]
        if occupant == desired_item:
            continue

        old_slot = slots.index(desired_item)
        moves.append((desired_item, target))
        slots[old_slot] = occupant
        slots[target] = desired_item

    return slots, moves


def sort_by_category(items):
    return sorted(
        items,
        key=lambda item: (
            item[1],
            item[2] == "",
            item[2].lower(),
            item[3],
            item[4],
        ),
    )


def verify_category_ordering():
    items = [
        ("gear-z", 4, "Zeta", 200, "13"),
        ("other-lot-b", 3, "", 7, "11"),
        ("healing-z", 0, "Zulu", 1883, "10"),
        ("healing-a", 0, "alpha", 1966, "9"),
        ("healing-a-lot", 0, "Alpha", 1883, "5"),
        ("other-named", 3, "Gadget", 100, "5"),
        ("weapon", 5, "Axe", 999, "2"),
        ("armor", 1, "Polish", 2993, "1"),
        ("imagination", 2, "Tea", 2198, "4"),
        ("gear-a", 4, "Alpha", 199, "7"),
        ("other-lot-a", 3, "", 6, "22"),
    ]
    desired = [
        ("healing-a-lot", 0, "Alpha", 1883, "5"),
        ("healing-a", 0, "alpha", 1966, "9"),
        ("healing-z", 0, "Zulu", 1883, "10"),
        ("armor", 1, "Polish", 2993, "1"),
        ("imagination", 2, "Tea", 2198, "4"),
        ("other-named", 3, "Gadget", 100, "5"),
        ("other-lot-a", 3, "", 6, "22"),
        ("other-lot-b", 3, "", 7, "11"),
        ("gear-a", 4, "Alpha", 199, "7"),
        ("gear-z", 4, "Zeta", 200, "13"),
        ("weapon", 5, "Axe", 999, "2"),
    ]
    result = sort_by_category(items)
    if result != desired:
        raise AssertionError(
            "Category order or alphabetical ordering mismatch: {}".format(result)
        )

    slots, _moves = generate_swap_sequence(
        [item[0] for item in items], [item[0] for item in result]
    )
    if slots != [item[0] for item in desired]:
        raise AssertionError("Category target order did not survive swap generation")


def verify_permutations(size):
    base = tuple(range(size))
    permutations_checked = 0

    for desired_tuple in itertools.permutations(base):
        slots, moves = generate_swap_sequence(list(reversed(base)), list(desired_tuple))

        if slots != list(desired_tuple):
            raise AssertionError(
                "Final order mismatch for size {}: desired={}, result={}".format(
                    size, desired_tuple, slots
                )
            )

        moved_ids = [item for item, _slot in moves]
        if len(moved_ids) != len(set(moved_ids)):
            raise AssertionError(
                "A move sequence contains duplicate items for size {}: {}".format(
                    size, moved_ids
                )
            )

        permutations_checked += 1

    return permutations_checked


if __name__ == "__main__":
    verify_category_ordering()
    print("Category priority, alphabetical ordering, and deterministic fallbacks passed")

    total = 0
    for size in (1, 2, 3, 4, 5, 6, 7):
        checked = verify_permutations(size)
        total += checked
        print("size {}: {} permutations passed".format(size, checked))

    named_cases = (
        ("already sorted", [0, 1, 2, 3], [0, 1, 2, 3]),
        ("reversed", [0, 1, 2, 3], [3, 2, 1, 0]),
        ("partially sorted", [0, 2, 1, 3], [0, 1, 2, 3]),
        ("cyclic", [0, 1, 2, 3], [1, 2, 3, 0]),
    )
    for name, current, desired in named_cases:
        result, moves = generate_swap_sequence(current, desired)
        if result != desired:
            raise AssertionError("{} failed: {}".format(name, result))
        print("{} case passed: {} moves".format(name, len(moves)))

    print("Phase 1 permutation check passed: {} permutations".format(total))
