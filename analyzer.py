from datetime import timedelta
from colorama import init, Back, Fore, Style
import pandas as pd
import re
init()
from admin_helper import *


def load_logs(filename):
    df = pd.read_csv(filename, skipinitialspace=True, skiprows=1)
    df['Дата'] = pd.to_datetime(df['Дата'], format="%d.%m.%Y, %H:%M:%S")
    df = df.sort_values(by='Дата').reset_index(drop=True)
    return df


def compress_history(history, time_threshold_minutes=5):
    if not history:
        return []

    compressed = []
    current_group = {
        'start_date': history[0][0],
        'end_date': history[0][0],
        'action_type': history[0][1],
        'text': history[0][2],
        'count': 1
    }

    for date, action_type, text in history[1:]:
        # Проверяем условия для группировки: совпадение типа и текста, время в пределах порога
        time_diff = date - current_group['start_date']
        same_action = (action_type == current_group['action_type'])
        same_text = (text == current_group['text'])
        within_time = (time_diff <= timedelta(minutes=time_threshold_minutes))

        if same_action and same_text and within_time:
            # Обновляем конечное время группы
            current_group['end_date'] = date
            current_group['count'] += 1
        else:
            # Завершаем текущую группу и начинаем новую
            compressed.append((
                current_group['start_date'],
                current_group['end_date'],
                current_group['action_type'],
                current_group['text'],
                current_group['count']
            ))
            current_group = {
                'start_date': date,
                'end_date': date,
                'action_type': action_type,
                'text': text,
                'count': 1
            }

    # Добавляем последнюю группу
    compressed.append((
        current_group['start_date'],
        current_group['end_date'],
        current_group['action_type'],
        current_group['text'],
        current_group['count']
    ))
    return compressed


class LogAnalyzer:
    def __init__(self):
        # Можно настроить фракции, проверяемые предметы и оружие
        self.faction_prefixes = ['LSPD', 'FIB', 'LSSD', 'MAY', 'PRIS', 'ARMY']
        self.weapon_names = ['Special Rifle', 'AP пистолет', 'Тазер', 'Carabine Riffle', 'Heavy Shotgun', 'Carbine Rifle', 'Pump Shotgun MK2', 'Tactical SMG']
        self.stackable_items = ['Анальгетик', 'Аптечка EMS', '7.62mm','Боевой стимулятор']

        self.weapons_pattern = '|'.join(re.escape(item) for item in self.weapon_names)
        self.factions_pattern = '|'.join(re.escape(f) for f in self.faction_prefixes)
        self.items_pattern = '|'.join(re.escape(item) for item in self.stackable_items)
        self.pattern = re.compile(
            rf'({self.weapons_pattern})\s*\(({self.factions_pattern})([^)]*)\)'
        )

    def analyze_leaks(self, filename):
        df = load_logs(filename)

        weapon_data = {}  # weapon_id -> state


        def get_item(weapon, item, serial):
            if weapon not in weapon_data:
                weapon_data[weapon] = {
                    "source": None,
                    "location": "unknown",
                    "in_transport": 0,
                    "in_family": 0,
                    "in_inventory": 0,
                    "in_apartment": 0,
                    "final_state": None,
                    "item": item,
                    "serial": serial,
                    "warning": False,
                    "history": [],
                }
            return weapon_data[weapon]

        for _, row in df.iterrows():
            text = str(row['Действие'])
            action_type = row['Тип']
            date = row['Дата']

            match = self.pattern.search(text)
            stackableMatch = False
            match2item = ''
            for stackable in self.stackable_items:
                if stackable in text:
                    stackableMatch = True
                    match2item = stackable
                    break
            if not match and not stackableMatch:
                continue
            if stackableMatch:
                item = match2item
                weapon = item
                serial = item
            else:
                item = match.group(1)
                weapon = match.group(2) + match.group(3)
                quantity = 1
                serial = match.group(3)

            w = get_item(weapon, item, serial)

            # сохраняем историю
            w["history"].append((date, action_type, text))

            # -------------------
            # ФРАКЦИОННЫЙ БОТ
            # -------------------
            if action_type == 'Фракционный бот' and 'Берет набор' in text:
                w["in_inventory"] += 1
                w["location"] = "inventory"
                if w["source"] is None:
                    w["source"] = {
                        "type": "Фракционный бот",
                        "log": text,
                        "date": date
                    }

            # -------------------
            # ФРАКЦИОННЫЙ ТРАНСПОРТ
            # -------------------
            elif action_type == 'Фракционный транспорт':
                if 'Забрал из транспорта' in text:
                    w["in_inventory"] += 1
                    w["in_transport"] = max(0, w["in_transport"] - 1)
                    w["location"] = "inventory"
                    if w["source"] is None:
                        w["source"] = {
                            "type": "Фракционный транспорт",
                            "log": text,
                            "date": date
                        }

                elif 'Положил в транспорт' in text:
                    w["in_inventory"] = max(0, w['in_inventory'] - 1)
                    w["in_transport"] += 1
                    w["location"] = "ftransport"

            # -------------------
            # ОБЫЧНЫЙ ТРАНСПОРТ
            # -------------------
            elif action_type == 'Транспорт':
                if 'Положил в транспорт' in text:
                    w["in_inventory"] = max(0, w['in_inventory'] - 1)
                    w["in_transport"] += 1
                    w["location"] = "ltransport"
                    w['warning'] = True

                elif 'Забрал из транспорта' in text:
                    w["in_inventory"] += 1
                    w["in_transport"] = max(0, w['in_transport'] - 1)
                    w["location"] = "inventory"

            # -------------------
            # СКЛАД СЕМЬИ
            # -------------------
            elif action_type == 'Семья':
                if 'Кладет' in text and 'на склад' in text:
                    w["in_inventory"] = max(0, w['in_inventory'] - 1)
                    w["in_family"] += 1
                    w["location"] = "family"
                    w['warning'] = 1
                elif 'Берет' in text and 'со склада' in text:
                    w["in_inventory"] += 1
                    w['in_family'] = max(0, w['in_family'] - 1)
                    w['location'] = 'inventory'
            # -------------------
            # ПРОДАЖА
            # -------------------
            elif action_type == 'DarkVito' and 'Создан лот' in text:
                w["in_inventory"] = max(0, w['in_inventory'] - 1)
                w["location"] = "sold"
                w["final_state"] = "sold"
            elif action_type == 'Фракционный крафт':
                w["in_inventory"] += 1
                w["location"] = "inventory"
                if w["source"] is None:
                    w["source"] = {
                        "type": "Фракционный крафт",
                        "log": text,
                        "date": date
                    }

            # -------------------
            # КВАРТИРА
            # -------------------
            elif action_type == 'Квартира':
                if 'Положил в квартиру' in text:
                    w["in_inventory"] = max(0, w['in_inventory'] - 1)
                    w["in_apartment"] += 1
                    w["location"] = "apartment"
                    w['warning'] = True
                elif 'Забрал из квартиры' in text:
                    w["in_inventory"] += 1
                    w["in_apartment"] = max(0, w['in_apartment'] - 1)
                    w["location"] = "inventory"
            elif action_type == 'Фракционный склад':
                if 'Берет со склада' in text:
                    w["in_inventory"] += 1
                    if w["source"] is None:
                        w["source"] = {
                            "type": "Фракционный склад",
                            "log": text,
                            "date": date
                        }
                elif 'Кладет на склад' in text:
                    w["in_inventory"] = max(0, w['in_inventory'] - 1)

            # -------------------
            # ПЕРЕДАЧА
            # -------------------
            elif action_type == 'Трейд':
                w["location"] = "transferred"
                w['warning'] = True
            elif action_type == 'Дом':
                if 'Положил' in text:
                    w['warning'] = True
                    w['location'] = 'house'
                    w["in_apartment"] += 1
                    w["in_inventory"] = max(0, w['in_inventory'] - 1)
                else:
                    w["in_inventory"] += 1
                    w["in_apartment"] = max(0, w['in_apartment'] - 1)
                    w["location"] = "inventory"

        # -------------------
        # ФИНАЛЬНАЯ ОЦЕНКА
        # -------------------
        leaks = []

        for weapon, w in weapon_data.items():

            # если явно продано
            if w["final_state"] == "sold":
                leaks.append((weapon, "Продано", w))

            # осталось где-то лежать
            elif w["in_transport"] > 0 and w['location'] != 'ftransport':
                w["final_state"] = "leak"
                leaks.append((weapon, "Осталось в транспорте", w))
            elif w['in_transport'] > 0 and w['location'] == 'ftransport':
                w["final_state"] = "good"
                leaks.append((weapon, "Осталось в фракционном транспорте", w))
            elif w["in_family"] > 0:
                w["final_state"] = "leak"
                leaks.append((weapon, "Осталось на складе", w))

            elif w["in_apartment"] > 0:
                w["final_state"] = "leak"
                leaks.append((weapon, "Осталось в квартире", w))

            # нет источника
            elif w["source"] is None:
                w["final_state"] = "leak"
                leaks.append((weapon, "Нет источника", w))

            if w['final_state'] is None and w['warning'] == True:
                w['final_state'] = 'warning'
                leaks.append((weapon, 'Подозрительные операции', w))
            w['history'] = compress_history(w['history'])
        return weapon_data, leaks

def log_checker():
    analyzer = LogAnalyzer()
    punishments_buffer = []  # Буфер для хранения наказаний

    print('Log Analyzer // by Powell')
    while True:
        print("-" * 40)
        print("Выберите действие:")
        print("1 - Начать проверку текущего файла")
        print("2 - Высветить все накопленные наказания")
        print("3 - Выйти")
        choice = input("Ваш выбор (1/2/3): ").strip()
        if choice == '1':
            print('Подгружаю информацию из текущего файла...')
            try:
                with open('logs.txt', 'r') as f:
                    userdata = f.readline().strip()
                    if not userdata:
                        print("Файл logs.txt пуст или первая строка отсутствует.")
                        continue
                    username = userdata.split(' ')[0]
                    userid = int(userdata.split(' ')[1].replace('[', '').replace(']', ''))
                print(username, userid)
                weapons, leaks = analyzer.analyze_leaks('logs.txt')
                if len(leaks) == 0:
                    print('[ANALYZE] Не найдено сливов!')
                    continue
                print("-" * 40)
                for weapon, reason, w in leaks:
                    print(f"{w['item']} {weapon} → {reason}", w['location'])
                    print(f"Серийный номер: {w['serial']}")
                    if w["source"]:
                        print(f"Источник: {w['source']['type']}")
                    else:
                        print("Источник: НЕ НАЙДЕН ⚠️")
                    for start_date, end_date, action_type, text, count in w["history"]:
                        print(f"{start_date} - {end_date} | {action_type} | {text}   x{count} раз")
                    print("-" * 40)
                print("Выговор от куратора")
                print(username, userid)
                footer = 'Хранение гос. имущества в'
                car, fam, home = 0, 0, 0
                for wn, r, w in leaks:
                    if w['in_transport'] > 0:
                        car = 1
                    if w['in_family'] > 0:
                        fam = 1
                    if w['in_apartment'] > 0:
                        home = 1
                if car != 0:
                    footer += ' т/с,'
                if fam != 0:
                    footer += ' складе орги,'
                if home != 0:
                    footer += ' складе дома/кв, '
                print(footer.removesuffix(','))
                print('```')
                for weapon, reason, w in leaks:
                    if w['item'] in analyzer.stackable_items or w['final_state'] != 'leak':
                        continue
                    else:
                        print(f"{w['item']} ({weapon})")
                print('```')
                print("**24 часа на то, чтобы сдать на склад фракции.** \n**1/1 - NEXT BAN**")
                print('[ANALYZE] СТАКАЕМЫЕ ПРЕДМЕТЫ - ПРОВЕРЯТЬ САМОСТОЯТЕЛЬНО, ОНИ НЕ ВНЕСЕНЫ В АВТОПРОВЕРКУ')
                print("-" * 40)
                punish_type = input(
                    "Введите наказание (время), если надо - добавить +warn, если пропустить - 0. -1 Для сохранения в логи программы "
                ).strip().lower()
                if punish_type == '0':
                    print('Наказание не выдано.')
                elif punish_type == '-1':
                    print('Сохранение информации о сливе в логи')
                    with open("warehouse_admin_logs.txt", "a", encoding="utf-8") as log_file:
                        log_file.write(f"{username} {userid}\n")
                        for weapon, reason, w in leaks:
                            log_file.write(f"{w['item']}\t({weapon})\t{w['source']}\t{w['history'][-1]}\n")
                        log_file.write("\n")
                else:
                    match = re.match(r'^(\d+)(?:\+?warn)?$', punish_type)
                    if match:
                        pr = int(match.group(1))
                        warn = 'warn' in punish_type
                        if pr > 0 or warn:
                            with open("warehouse_admin_logs.txt", "a", encoding="utf-8") as log_file:
                                log_file.write(f"{username} {userid}\n")
                                for weapon, reason, w in leaks:
                                    log_file.write(f"{w['item']} ({weapon})  {w['source']} {w['history'][-1]}\n")
                                log_file.write("\n")
                        if pr > 0:
                            punish = f"offprison {userid} {pr} Слив склада {ADMIN_FRACTION} (вернуть гос. имущество из {"т/с" if car else ""} {"орги" if fam else ""} {"кв/дома" if home else ""}) // by {ADMIN_NAME}".replace('  ',' ').replace(' )',')')
                            print(punish)
                            punishments_buffer.append(punish)
                        if warn:
                            warn = f'offwarn {userid} Слив склада {ADMIN_FRACTION} // by {ADMIN_NAME}'
                            print(warn)
                            punishments_buffer.append(warn)
                    else:
                        print('Ошибка распознования ',punish_type)
            except FileNotFoundError:
                print("Ошибка: файл logs.txt не найден.")

        elif choice == '2':
            if punishments_buffer:
                print("\nНакопленные наказания:")
                print("-" * 40)
                for p in punishments_buffer:
                    print(p)
                print("-" * 40)
            else:
                print("Накопленных наказаний нет.")

        elif choice == '3':
            break
        else:
            print("Неверный выбор. Попробуйте снова.")

if __name__ == '__main__':
    log_checker()

