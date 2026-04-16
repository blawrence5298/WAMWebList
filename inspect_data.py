import pandas as pd
import os

def inspect_excel(path):
    print(f"\n--- Inspecting: {path} ---")
    if not os.path.exists(path):
        print("File not found.")
        return
    try:
        xl = pd.ExcelFile(path)
        for sheet in xl.sheet_names:
            print(f"\n--- Sheet: {sheet} ---")
            df = pd.read_excel(path, sheet_name=sheet, header=None, nrows=50)
            for i, row in df.iterrows():
                if row.notnull().sum() > 5: # Likely a header row if many columns are present
                    print(f"Potential header at row {i}: {row.tolist()}")
                    break
    except Exception as e:
        print(f"Error: {e}")

inspection_path = r"c:\Users\blawr\Desktop\WAM\WAM Web Lists\CalCatsExports\Inspection Export\Current.xlsx"
location_path = r"c:\Users\blawr\Desktop\WAM\WAM Web Lists\CalCatsExports\Location Export\Current.xlsx"

inspect_excel(inspection_path)
inspect_excel(location_path)
