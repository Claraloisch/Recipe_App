
import csv
import os
import argparse
import mysql.connector
from decimal import Decimal


def recipe_exists(cursor, recipe_id):

    cursor.execute("""
        SELECT recipe_id
        FROM recipes
        WHERE recipe_id = %s
    """, (recipe_id,))

    return cursor.fetchone()

def read_csv(filename):
    """Read a CSV file and return its rows as dictionaries."""
    with open(filename, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        # remove whitespace and BOM from field names
        reader.fieldnames = [field.strip().replace('\ufeff', '') for field in reader.fieldnames]
        content = list(reader)
        return content


def create_tables(cursor):

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recipes (
            recipe_id INT AUTO_INCREMENT PRIMARY KEY,
            recipe_name VARCHAR(255) NOT NULL,
            author VARCHAR(255),
            category VARCHAR(100),
            cuisine VARCHAR(100),
            recipe_yield VARCHAR(100),
            nutrition_info TEXT,
            prep_time VARCHAR(100),
            cook_time VARCHAR(100),
            total_time VARCHAR(100)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recipe_ingredients (
            ingredient_id INT AUTO_INCREMENT PRIMARY KEY,
            recipe_id INT NOT NULL,
            quantity DECIMAL(10, 3),
            unit VARCHAR(50),
            ingredient_name VARCHAR(255) NOT NULL,
            notes TEXT,
            sort_order INT,
            FOREIGN KEY (recipe_id)
                REFERENCES recipes(recipe_id)
                ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recipe_instructions (
            instruction_id INT AUTO_INCREMENT PRIMARY KEY,
            recipe_id INT NOT NULL,
            step_number INT NOT NULL,
            instruction TEXT NOT NULL,
            FOREIGN KEY (recipe_id)
                REFERENCES recipes(recipe_id)
                ON DELETE CASCADE
        )
    """)

    # Create recipe notes table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS recipe_notes (
            note_id INT AUTO_INCREMENT PRIMARY KEY,
            note_number INT NOT NULL,
            recipe_id INT NOT NULL,
            note TEXT NOT NULL,
            UNIQUE (recipe_id, note_number),
            FOREIGN KEY (recipe_id)
                REFERENCES recipes(recipe_id)
                ON DELETE CASCADE
        )
    """)


def import_recipe(info_file, ingredients_file, instructions_file, notes_file):

    connection = None
    cursor = None

    try:
        # Connect to MySQL
        connection = mysql.connector.connect(
            host="localhost",
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", "password"),
            database="recipes"
        )

        cursor = connection.cursor()

        print("Connected to MySQL database.")

        # Create tables if needed
        create_tables(cursor)

        # Read CSV files
        info = read_csv(info_file)
        ingredients = read_csv(ingredients_file)
        instructions = read_csv(instructions_file)
        notes = read_csv(notes_file)

        if len(info) != 1:
            raise ValueError(
                "Expected exactly one recipe in the Info CSV."
            )

        if not ingredients or not instructions:
            raise ValueError(
                "Ingredients and instructions CSV files cannot be empty."
            )
        # Filter out completely empty note rows
        valid_notes = []

        for note in notes:

            recipe_source_id = (note.get("recipe_id") or "").strip()
            note_number = (note.get("note_number") or "").strip()
            note_text = (note.get("note") or "").strip()

            # All three columns empty means this recipe has no note
            if not recipe_source_id and not note_number and not note_text:
                continue

            # Partially completed note records are invalid
            if not recipe_source_id or not note_number or not note_text:
                raise ValueError(
                    "Each Notes CSV record must contain recipe_id, "
                    "note_number, and note. Completely empty rows "
                    "are allowed."
                )

            valid_notes.append({
                "recipe_id": recipe_source_id,
                "note_number": note_number,
                "note": note_text
            })

        # Verify the CSV files reference the same source recipe
        source_ids = {
            int(row["recipe_id"]) for row in info
        }
        source_ids.update(
            int(row["recipe_id"]) for row in ingredients
        )
        source_ids.update(
            int(row["recipe_id"]) for row in instructions
        )

        # Only include Notes CSV records that contain actual notes
        source_ids.update(
            int(note["recipe_id"]) for note in valid_notes
        )

        if len(source_ids) != 1:
            raise ValueError(
                "Info, Ingredients, Instructions, and Notes must reference "
                "the same source recipe_id."
            )

        # Check if recipe already exists
        recipe = info[0]
        recipe_id = source_ids.pop()

        if recipe_id <= 0:
            raise ValueError("Recipe ID must be a positive integer.")

        existing_recipe = recipe_exists(
            cursor,
            recipe_id
        )

        if existing_recipe:
            print(f"Updating existing recipe ID: {recipe_id}")

            update_recipe(cursor, recipe, recipe_id)
            update_ingredients(cursor, ingredients, recipe_id)
            update_instructions(cursor, instructions, recipe_id)
            update_notes(cursor, valid_notes, recipe_id)

            # Commit transaction
            connection.commit()

            print("\nRecipe successfully updated!")
        
        else: 
            # Insert recipe information
            print(f"Inserting new recipe ID: {recipe_id}")

            insert_recipe(cursor, recipe, recipe_id)
            insert_ingredients(cursor, ingredients, recipe_id)
            insert_instructions(cursor, instructions, recipe_id)
            insert_notes(cursor, valid_notes, recipe_id)

            # Commit transaction
            connection.commit()

            print("\nRecipe successfully imported!")

    except Exception as error:

        if connection and connection.is_connected():
            connection.rollback()

        print(f"Error importing recipe: {error}")

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
            print("MySQL connection closed.")

def update_recipe(cursor, recipe, recipe_id):
    cursor.execute("""
        UPDATE recipes
        SET
            recipe_name = %s,
            author = %s,
            category = %s,
            cuisine = %s,
            recipe_yield = %s,
            nutrition_info = %s,
            prep_time = %s,
            cook_time = %s,
            total_time = %s
        WHERE recipe_id = %s
    """, (
        recipe["recipe_name"],
        recipe["author"],
        recipe["category"],
        recipe["cuisine"],
        recipe["yield"],
        recipe["nutrition_info"] or None,
        recipe["prep_time"],
        recipe["cook_time"] or None,
        recipe["total_time"],
        recipe_id
    ))

    print(f"Updated recipe with ID: {recipe_id}")

def update_ingredients(cursor, ingredients, recipe_id):
    # Delete existing ingredients for the recipe
    cursor.execute("""
        DELETE FROM recipe_ingredients
        WHERE recipe_id = %s
    """, (recipe_id,))

    # Insert new ingredients
    insert_ingredients(cursor, ingredients, recipe_id)

    print(f"Updated ingredients for recipe ID: {recipe_id}")

def update_instructions(cursor, instructions, recipe_id):
    # Delete existing instructions for the recipe
    cursor.execute("""
        DELETE FROM recipe_instructions
        WHERE recipe_id = %s
    """, (recipe_id,))

    # Insert new instructions
    insert_instructions(cursor, instructions, recipe_id)

    print(f"Updated instructions for recipe ID: {recipe_id}")

def update_notes(cursor, valid_notes, recipe_id):
    # Delete existing notes for the recipe
    cursor.execute("""
        DELETE FROM recipe_notes
        WHERE recipe_id = %s
    """, (recipe_id,))

    # Insert new notes only if actual notes exist
    insert_notes(cursor, valid_notes, recipe_id)

    print(f"Updated notes for recipe ID: {recipe_id}")

def insert_recipe(cursor, recipe, recipe_id):
    # Insert recipe information
    cursor.execute("""
        INSERT INTO recipes (
            recipe_id,
            recipe_name,
            author,
            category,
            cuisine,
            recipe_yield,
            nutrition_info,
            prep_time,
            cook_time,
            total_time
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (
        recipe_id,
        recipe["recipe_name"],
        recipe["author"],
        recipe["category"],
        recipe["cuisine"],
        recipe["yield"],
        recipe["nutrition_info"] or None,
        recipe["prep_time"],
        recipe["cook_time"] or None,
        recipe["total_time"]
    ))

    print(f"Inserted recipe with ID: {recipe_id}")

def insert_ingredients(cursor, ingredients, recipe_id):
    # Insert ingredients
    ingredient_query = """
        INSERT INTO recipe_ingredients (
            recipe_id,
            quantity,
            unit,
            ingredient_name,
            notes,
            sort_order
        )
        VALUES (%s, %s, %s, %s, %s, %s)
    """

    for ingredient in ingredients:

        quantity = (
            Decimal(ingredient["quantity"])
            if ingredient["quantity"].strip()
            else None
        )

        cursor.execute(ingredient_query, (
            recipe_id,
            quantity,
            ingredient["unit"] or None,
            ingredient["ingredient_name"],
            ingredient["notes"] or None,
            int(ingredient["sort_order"])
        ))

    print(f"Inserted {len(ingredients)} ingredients.")

def insert_instructions(cursor, instructions, recipe_id):
    # Insert instructions
    instruction_query = """
        INSERT INTO recipe_instructions (
            recipe_id,
            step_number,
            instruction
        )
        VALUES (%s, %s, %s)
    """

    for instruction in instructions:

        cursor.execute(instruction_query, (
            recipe_id,
            int(instruction["step_number"]),
            instruction["instruction"]
        ))

    print(f"Inserted {len(instructions)} instructions.")

def insert_notes(cursor, valid_notes, recipe_id):
    # Insert notes only if actual notes exist
    if valid_notes:

        note_query = """
            INSERT INTO recipe_notes (
                recipe_id,
                note_number,
                note
            )
            VALUES (%s, %s, %s)
        """

        for note in valid_notes:

            cursor.execute(note_query, (
                recipe_id,
                int(note["note_number"]),
                note["note"]
            ))

        print(f"Inserted {len(valid_notes)} notes.")

    else:
        print("No notes associated with this recipe. Skipping notes.")
    