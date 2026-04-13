"""Utility functions with performance issues."""


def find_duplicates(items):
    """Find duplicate items in a list."""
    # Performance: O(n^2) when a set-based approach would be O(n)
    duplicates = []
    for i, item in enumerate(items):
        for j, other in enumerate(items):
            if i != j and item == other and item not in duplicates:
                duplicates.append(item)
    return duplicates


def merge_dicts(dict_list):
    """Merge a list of dictionaries."""
    # Style: inconsistent naming (camelCase mixed with snake_case)
    finalResult = {}
    for d in dict_list:
        for key, value in d.items():
            finalResult[key] = value
    return finalResult
