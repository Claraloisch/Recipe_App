import os
from os import listdir
from itertools import batched

from import_recipes import import_recipe

if __name__ == "__main__":

    # Locate Recipe_Creator directory
    target_name = "Recipe_Creator"
    search_root = os.path.expanduser("~")  # User home directory

    found_path = None
    for root, dirs, files in os.walk(search_root):
        if target_name in dirs:
            found_path = os.path.join(root, target_name)
            break

    if found_path is None:
        print(f"Directory '{target_name}' not found.")
        raise SystemExit(1)
    elif found_path:
        try:
            recipe_library_dir = "Recipe_Library"
            recipe_library_path = os.path.join(found_path, recipe_library_dir)
            for folder in listdir(recipe_library_path):
                folder_path = os.path.join(recipe_library_path, folder)
                if os.path.isdir(folder_path):
                    csv_files = [os.path.join(folder_path, f) for f in listdir(folder_path) if f.endswith(".csv")]
                    for group in batched(csv_files, 4):
                        if len(group) == 4:
                            info_file, ingredients_file, instructions_file, notes_file = group
                            import_recipe(info_file, ingredients_file, instructions_file, notes_file)

        except Exception as e:
            print(f"Error constructing path: {e}")
            raise SystemExit(1)
