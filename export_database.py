
from database import get_db_connection
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from pathlib import Path


# Excel file location
EXCEL_FILE = Path(__file__).with_name(
    "LifeAssist_Database.xlsx"
)


def export_database():

    connection = get_db_connection()

    try:
        workbook = Workbook()

        # Remove default worksheet
        default_sheet = workbook.active
        workbook.remove(default_sheet)

        # Get all database table names
        tables = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """).fetchall()

        if not tables:
            print("No tables found in database.")
            return

        for table in tables:

            table_name = table["name"]

            # Read table data
            cursor = connection.execute(
                f'SELECT * FROM "{table_name}"'
            )

            columns = [column[0] for column in cursor.description]

            # Do not export password information
            safe_columns = [
                column for column in columns
                if column.lower() != "password"
            ]

            rows = cursor.fetchall()

            # Create worksheet
            sheet = workbook.create_sheet(
                title=table_name[:31]
            )

            # Add headings
            sheet.append(safe_columns)

            # Style headings
            for cell in sheet[1]:
                cell.font = Font(
                    bold=True,
                    color="FFFFFF"
                )
                cell.fill = PatternFill(
                    start_color="5145CD",
                    end_color="5145CD",
                    fill_type="solid"
                )
                cell.alignment = Alignment(
                    horizontal="center"
                )

            # Add records
            for row in rows:

                record = [
                    row[column] for column in safe_columns
                ]

                sheet.append(record)

            # Format worksheet
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions

            for column_cells in sheet.columns:

                max_length = 0
                column_letter = get_column_letter(
                    column_cells[0].column
                )

                for cell in column_cells:
                    if cell.value is not None:
                        max_length = max(
                            max_length,
                            len(str(cell.value))
                        )

                sheet.column_dimensions[
                    column_letter
                ].width = min(max_length + 4, 40)

            print(
                f"Exported: {table_name} "
                f"({len(rows)} records)"
            )

        # Save Excel file
        workbook.save(EXCEL_FILE)

        print("\nExcel export completed successfully!")
        print("File location:", EXCEL_FILE.resolve())

    finally:
        connection.close()


if __name__ == "__main__":
    export_database()
