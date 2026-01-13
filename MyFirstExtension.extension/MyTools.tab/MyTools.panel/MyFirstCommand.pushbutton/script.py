# """Calculates total volume of all walls in the model."""

# from Autodesk.Revit import DB
# doc = __revit__.ActiveUIDocument.Document

# # Creating collector instance and collecting all the walls from the model
# wall_collector = DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Walls).WhereElementIsNotElementType()


# # Iterate over wall and collect Volume data
# total_volume = 0.0

# for wall in wall_collector:
#     vol_param = wall.Parameter[DB.BuiltInParameter.HOST_VOLUME_COMPUTED]
#     if vol_param:
#         total_volume = total_volume + vol_param.AsDouble()

# # now that results are collected, print the total
# print("Total Volume is: {}".format(total_volume))


# """ Splits a selected column into two separate columns at a user-selected intermediate level. """
# # -*- coding: utf-8 -*-

""" Splits a selected column into two separate columns at a user-selected intermediate level. """
# -*- coding: utf-8 -*-

import System # <--- REQUIRED for creating the List of ElementIds at the end
from pyrevit import revit, DB, UI, forms, script # <--- Added 'script' here
from Autodesk.Revit.DB import Transaction, ElementTransformUtils, XYZ, BuiltInParameter

# Get the current document and selection
doc = revit.doc
uidoc = revit.uidoc
selection = revit.get_selection()

# 1. Validation: Check if a column is selected
if len(selection) != 1:
    forms.alert("Please select exactly one column.", exitscript=True)

col = selection[0]

# Check if it is a structural or architectural column
valid_categories = [
    int(DB.BuiltInCategory.OST_StructuralColumns),
    int(DB.BuiltInCategory.OST_Columns)
]

if col.Category.Id.IntegerValue not in valid_categories:
    forms.alert("Selected element is not a column.", exitscript=True)

# 2. Get Column Parameters (Levels)
# We use BuiltInParameters to safely get Base and Top constraints
base_level_param = col.get_Parameter(BuiltInParameter.FAMILY_BASE_LEVEL_PARAM)
top_level_param = col.get_Parameter(BuiltInParameter.FAMILY_TOP_LEVEL_PARAM)

if not base_level_param or not top_level_param:
     forms.alert("Column does not have standard Base/Top level parameters.", exitscript=True)

base_level_id = base_level_param.AsElementId()
top_level_id = top_level_param.AsElementId()

base_level = doc.GetElement(base_level_id)
top_level = doc.GetElement(top_level_id)

if not base_level or not top_level:
    forms.alert("Column constraints are invalid (Base or Top level is missing).", exitscript=True)

# 3. Find potential Split Levels
# Get all levels in the project
all_levels = DB.FilteredElementCollector(doc)\
               .OfClass(DB.Level)\
               .WhereElementIsNotElementType()\
               .ToElements()

# Filter levels that are strictly BETWEEN the column base and top
possible_split_levels = []
col_base_elev = base_level.Elevation
col_top_elev = top_level.Elevation

# Sort levels by elevation for the UI
all_levels = sorted(all_levels, key=lambda x: x.Elevation)

for lvl in all_levels:
    # Use a small tolerance for float comparison if needed, but strict < > is usually fine here
    if col_base_elev < lvl.Elevation < col_top_elev:
        possible_split_levels.append(lvl)

if not possible_split_levels:
    forms.alert("No levels found between the column's Base and Top levels.", exitscript=True)

# 4. UI: Ask User to pick a level
selected_split_level = forms.SelectFromList.show(
    possible_split_levels,
    name_attr='Name',
    title='Select Level to Split Column At',
    multiselect=False
)

if not selected_split_level:
    script.exit() # User cancelled

# 5. Execution: Split the Column
t = Transaction(doc, "Split Column")
t.Start()

try:
    # A. Copy the element in place (Zero vector translation)
    # This creates the "Upper" column identical to the "Lower" one initially
    copied_element_ids = ElementTransformUtils.CopyElement(
        doc, 
        col.Id, 
        XYZ.Zero
    )
    new_col_id = copied_element_ids[0]
    new_col = doc.GetElement(new_col_id)

    # B. Modify the ORIGINAL Column (The Bottom Part)
    # Set Top Level -> Split Level
    # Set Top Offset -> 0 (clean cut)
    col.get_Parameter(BuiltInParameter.FAMILY_TOP_LEVEL_PARAM).Set(selected_split_level.Id)
    col.get_Parameter(BuiltInParameter.FAMILY_TOP_LEVEL_OFFSET_PARAM).Set(0.0)

    # C. Modify the NEW Column (The Top Part)
    # Set Base Level -> Split Level
    # Set Base Offset -> 0
    # Top Level remains the original Top Level (already copied)
    new_col.get_Parameter(BuiltInParameter.FAMILY_BASE_LEVEL_PARAM).Set(selected_split_level.Id)
    new_col.get_Parameter(BuiltInParameter.FAMILY_BASE_LEVEL_OFFSET_PARAM).Set(0.0)

    t.Commit()
    
    # Optional: Select the two resulting columns for visual confirmation
    # We need to create a .NET List for SetElementIds
    new_selection_ids = System.Collections.Generic.List[DB.ElementId]()
    new_selection_ids.Add(col.Id)
    new_selection_ids.Add(new_col_id)
    
    uidoc.Selection.SetElementIds(new_selection_ids)

except Exception as e:
    t.RollBack()
    forms.alert("Error splitting column: {}".format(e))

    