import argparse

import lxml.etree as ET
import csv

from src.common.runio import add_output_args, check_input, check_output, write_run_log


def inject_dates(xml_path, csv_path, output_path):
    # 1. Грузим XML
    parser = ET.XMLParser(remove_blank_text=False)
    tree = ET.parse(xml_path, parser)
    root = tree.getroot()
    ns = {'tei': 'http://www.tei-c.org/ns/1.0', 'xml': 'http://www.w3.org/XML/1998/namespace'}

    # 2. Читаем CSV и инжектим ref
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f, delimiter=';')
        for row in reader:
            d_id = row['id'].strip()
            d_ref = row['event_ref'].strip()
        
            if d_ref:
                # Ищем элемент с таким xml:id и ставим ему ref
                element = root.xpath(f"//*[@xml:id='{d_id}']", namespaces=ns)
                if element:
                    element[0].set("ref", d_ref)

    # 3. Сохраняем
    tree.write(output_path, encoding="utf-8", xml_declaration=True)
    print(f"Готово. Файл сохранен: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Перенести event_ref из CSV дат в атрибут ref элементов XML.")
    parser.add_argument("--input-xml", required=True, help="XML с xml:id дат (выход extract_dates).")
    parser.add_argument("--dates-csv", required=True, help="CSV с заполненным столбцом event_ref.")
    parser.add_argument("--output-xml", required=True)
    add_output_args(parser)
    args = parser.parse_args()
    xml_path, csv_path = check_input(args.input_xml), check_input(args.dates_csv)
    out = check_output(args.output_xml, args)
    inject_dates(xml_path, csv_path, out)
    write_run_log([out], [xml_path, csv_path])


if __name__ == "__main__":
    main()
