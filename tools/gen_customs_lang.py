#!/usr/bin/env python3
"""
Writes the customs workshop's entries into the language files, and adds its sounds to sounds.json. Safe to run
again after adding an option to dev.golfgti.tuning.Tuning; other keys in the language files are left alone.

Run from the repository root: python3 tools/gen_customs_lang.py
"""
import json
import os
from collections import OrderedDict

ASSETS = os.path.join("src", "main", "resources", "assets", "golfgti")

SLOTS = OrderedDict([
    ("repair", ("Repair", "Ремонт", None)),
    ("paint", ("Respray", "Покраска", None)),
    ("finish", ("Paint Finish", "Тип покрытия", [
        ("Gloss", "Глянец"), ("Metallic", "Металлик"), ("Pearlescent", "Перламутр"), ("Matte", "Матовое"), ("Chrome", "Хром")])),
    ("livery", ("Livery", "Винил", [
        ("None", "Нет"), ("Twin Racing Stripes", "Двойные гоночные полосы"), ("Offset Stripe", "Смещённая полоса"),
        ("Rally Side Stripes", "Раллийные полосы"), ("Flames", "Пламя"), ("Chequered Roof", "Шахматная крыша")])),
    ("front_bumper", ("Front Bumper", "Передний бампер", [
        ("Standard", "Стандартный"), ("Chin Spoiler", "С нижней губой"), ("Sport Bumper", "Спортивный"), ("Rally Lamp Bar", "Раллийный с фарами")])),
    ("rear_bumper", ("Rear Bumper", "Задний бампер", [
        ("Standard", "Стандартный"), ("Sport Valance", "Спортивная юбка"), ("Carbon Diffuser", "Карбоновый диффузор")])),
    ("skirts", ("Side Skirts", "Пороги", [
        ("None", "Нет"), ("Sport Skirts", "Спортивные пороги"), ("Wide Arch Kit", "Расширители арок")])),
    ("spoiler", ("Spoiler", "Спойлер", [
        ("None", "Нет"), ("Roof Spoiler", "Спойлер на крыше"), ("Ducktail", "«Утиный хвост»"), ("Carbon GT Wing", "Карбоновое антикрыло")])),
    ("bonnet", ("Bonnet", "Капот", [
        ("Standard", "Стандартный"), ("Louvred Vents", "Жабры"), ("Ram-Air Scoop", "Воздухозаборник")])),
    ("wheels", ("Wheels", "Диски", [
        ("Standard Alloys", "Стандартные"), ("Monza 5-Spoke", "Monza, 5 спиц"), ("Cross-Spoke Mesh", "Сетчатые"),
        ("Deep Dish", "С глубокой полкой"), ("Turbine", "Турбина"), ("Rally 8-Spoke", "Раллийные, 8 спиц")])),
    ("rim_color", ("Wheel Colour", "Цвет дисков", [
        ("Silver", "Серебристый"), ("Gloss Black", "Чёрный"), ("Gunmetal", "Графит"), ("White", "Белый"),
        ("Gold", "Золотой"), ("Bronze", "Бронза"), ("Red", "Красный"), ("Blue", "Синий")])),
    ("tint", ("Window Tint", "Тонировка", [
        ("None", "Нет"), ("Light Smoke", "Лёгкая"), ("Dark Smoke", "Тёмная"), ("Limo", "Лимузин")])),
    ("neon", ("Neon Underglow", "Неоновая подсветка", [
        ("None", "Нет"), ("White", "Белая"), ("Electric Blue", "Синяя"), ("Mint Green", "Зелёная"), ("Hot Red", "Красная"),
        ("Purple", "Фиолетовая"), ("Orange", "Оранжевая"), ("Cyan", "Голубая")])),
    ("headlights", ("Headlights", "Фары", [
        ("Halogen", "Галоген"), ("Xenon", "Ксенон"), ("Rally Yellow", "Жёлтые раллийные")])),
    ("engine", ("Engine", "Двигатель", [
        ("Standard 1.8 8V", "Стандартный 1.8 8V"), ("Stage 1: Chip & Cam", "Ступень 1: чип и распредвал"), ("Stage 2: 16V Head", "Ступень 2: головка 16V"),
        ("Stage 3: 2.0 16V", "Ступень 3: 2.0 16V"), ("Stage 4: Race Build", "Ступень 4: гоночный")])),
    ("turbo", ("Turbo", "Турбонаддув", [
        ("None", "Нет"), ("Turbo Kit", "Турбокит"), ("Big Turbo & Intercooler", "Большая турбина и интеркулер")])),
    ("exhaust", ("Exhaust", "Выхлоп", [
        ("Standard", "Стандартный"), ("Sport Silencer", "Спортивный глушитель"), ("Twin Tailpipes", "Двойной выхлоп"), ("Straight-Through Titanium", "Прямоток, титан")])),
    ("transmission", ("Transmission", "Трансмиссия", [
        ("Standard", "Стандартная"), ("Short Shifter", "Короткоходная кулиса"), ("Sport Gearbox", "Спортивная КПП"), ("Race Dog Box", "Гоночная кулачковая КПП")])),
    ("brakes", ("Brakes", "Тормоза", [
        ("Standard", "Стандартные"), ("Street Brakes", "Городские"), ("Sport Brakes", "Спортивные"), ("Race Brakes", "Гоночные")])),
    ("suspension", ("Suspension", "Подвеска", [
        ("Standard", "Стандартная"), ("Lowering Springs", "Заниженные пружины"), ("Street Coilovers", "Городские койловеры"),
        ("Sport Coilovers", "Спортивные койловеры"), ("Competition", "Гоночная")])),
    ("tyres", ("Tyres", "Шины", [
        ("Standard", "Стандартные"), ("Sport", "Спортивные"), ("Semi-Slick", "Полуслики"), ("All-Terrain", "Вездеходные")])),
    ("armour", ("Reinforcement", "Усиление кузова", [
        ("None", "Нет"), ("Strut Braces", "Распорки"), ("Half Cage", "Полукаркас"), ("Full Roll Cage", "Каркас безопасности")])),
    ("horn", ("Horn", "Сигнал", [
        ("Standard", "Стандартный"), ("Sport Air Horn", "Спортивный пневмосигнал"), ("Truck Horn", "Гудок грузовика"), ("Classic Klaxon", "Классический клаксон")])),
])

# Names a slot's options go by on other vehicles: <slot>_<variant>, as dev.golfgti.tuning.Tuning.variant has it. A name
# of its own for the slot comes first where the truck has one.
VARIANTS = OrderedDict([
    ("engine_estate", (None, [
        ("Standard 2.3 B230F", "Стандартный 2.3 B230F"), ("Stage 1: Chip & Cam", "Ступень 1: чип и распредвал"), ("Stage 2: Ported Head & Manifold", "Ступень 2: доработанная головка и коллектор"),
        ("Stage 3: 2.5 Stroker 16V", "Ступень 3: 2.5 строкер 16V"), ("Stage 4: Race Build", "Ступень 4: гоночный")])),
    ("engine_crew_pickup", (None, [
        ("Standard 2.5 200Tdi", "Стандартный 2.5 200Tdi"), ("Stage 1: Pump Tune & Intercooler", "Ступень 1: настройка ТНВД и интеркулер"), ("Stage 2: Hybrid Turbo", "Ступень 2: гибридная турбина"),
        ("Stage 3: 2.8 Stroker", "Ступень 3: 2.8 строкер"), ("Stage 4: Competition Diesel", "Ступень 4: спортивный дизель")])),
    ("engine_box_truck", (None, [
        ("Standard 4.0 OM 364 A", "Стандартный 4.0 OM 364 A"), ("Stage 1: Pump Tune", "Ступень 1: настройка ТНВД"), ("Stage 2: Charge Cooler", "Ступень 2: охладитель наддува"),
        ("Stage 3: 6.0 OM 366 LA", "Ступень 3: 6.0 OM 366 LA"), ("Stage 4: Race Truck Build", "Ступень 4: гоночный грузовик")])),
    ("engine_dump_truck", (None, [
        ("Standard 14.9 YaMZ-238", "Стандартный 14.9 ЯМЗ-238"), ("Stage 1: Pump Tune", "Ступень 1: настройка ТНВД"), ("Stage 2: Free-Flow Intake & Exhaust", "Ступень 2: впуск и выпуск"),
        ("Stage 3: YaMZ-238 Turbo", "Ступень 3: ЯМЗ-238 с турбонаддувом"), ("Stage 4: Rally-Raid Build", "Ступень 4: для ралли-рейдов")])),
    ("engine_bulldozer", (None, [
        ("Standard 10.5 Cat 3306", "Стандартный 10.5 Cat 3306"), ("Stage 1: Rack Tune", "Ступень 1: настройка рейки"), ("Stage 2: Bigger Injectors", "Ступень 2: форсунки большей подачи"),
        ("Stage 3: Aftercooled 3306 DITA", "Ступень 3: 3306 DITA с охлаждением наддува"), ("Stage 4: Pulling Build", "Ступень 4: для трактор-пуллинга")])),
    ("spoiler_estate", (("Roof", "Крыша"), [
        ("Bare", "Без оснащения"), ("Roof Spoiler", "Спойлер над дверью багажника"), ("Roof Rack", "Багажник-корзина"), ("Roof Box", "Бокс на крыше")])),
    ("spoiler_defender", (("Load Gear", "Оснащение"), [
        ("None", "Нет"), ("Roll Bar with Lamps", "Дуга с фарами"), ("Cab Roof Rack with Lamps", "Багажник на крыше кабины с фарами"), ("Expedition Rack", "Экспедиционный багажник")])),
    ("bonnet_defender", (None, [
        ("Standard", "Стандартный"), ("Louvred Vents", "Жабры"), ("Raised Air Intake", "Шноркель")])),
    ("front_bumper_truck", (None, [
        ("Standard", "Стандартный"), ("Chrome Bull Bar", "Хромированный кенгурятник"), ("Bull Bar with Spot Lamps", "Кенгурятник с прожекторами"), ("Steel Bumper", "Стальной бампер")])),
    ("rear_bumper_truck", (None, [
        ("Standard", "Стандартный"), ("Tow Coupling", "Тягово-сцепное устройство"), ("Chevron Underrun Bar", "Противоподкатный брус с шевронами")])),
    ("skirts_truck", (("Side Guards", "Боковая защита"), [
        ("None", "Нет"), ("Side Underrun Rails", "Боковые противоподкатные брусья")])),
    ("spoiler_truck", (("Cab Roof", "Крыша кабины"), [
        ("Bare", "Без оснащения"), ("Sun Visor with Marker Lamps", "Козырёк с габаритными огнями"), ("Roof Light Bar", "Люстра на крыше"), ("Visor and Light Bar", "Козырёк и люстра")])),
    ("bonnet_truck", (("Air Horns", "Пневмосигналы"), [
        ("None", "Нет"), ("Twin Chrome Air Horns", "Два хромированных горна")])),
    ("wheels_truck", (None, [
        ("Standard Steel", "Стандартные стальные"), ("Chrome Wheel Trims", "Хромированные колпаки"), ("Polished Alloys", "Полированные литые"), ("Black Steel", "Чёрные стальные")])),
    ("exhaust_truck", (None, [
        ("Standard", "Стандартный"), ("Chrome Stack", "Хромированная труба за кабиной"), ("Twin Chrome Stacks", "Две хромированные трубы"), ("Straight-Through Stacks", "Прямоточные трубы")])),
    ("livery_truck", (("Body Livery", "Оформление кузова"), [
        ("None", "Нет"), ("Haulage Stripe", "Полоса перевозчика"), ("Hazard Chevrons", "Сигнальные шевроны"), ("Carbon Panels", "Карбоновые панели")])),
    ("suspension_truck", (None, [
        ("Standard", "Стандартная"), ("Heavy-Duty Springs", "Усиленные рессоры"), ("Raised Chassis", "Поднятое шасси")])),
    ("tyres_truck", (None, [
        ("Standard", "Стандартные"), ("All-Terrain", "Вездеходные"), ("Mud-Terrain", "Грязевые")])),
    ("front_bumper_dozer", (("Blade", "Отвал"), [
        ("Straight Blade", "Прямой отвал"), ("Semi-U Blade", "Полусферический отвал"), ("Rock Guard", "Козырёк для камня"), ("U Blade with Rock Guard", "Сферический отвал с козырьком")])),
    ("rear_bumper_dozer", (("Ripper", "Рыхлитель"), [
        ("Drawbar", "Тяговый брус"), ("Three-Shank Ripper", "Трёхзубый рыхлитель")])),
    ("spoiler_dozer", (("Cab Guard", "Защита кабины"), [
        ("Open Canopy", "Открытый навес"), ("Forestry Sweeps and Screens", "Лесные отбойники и решётки"),
        ("Killdozer Armour", "Броня «Киллдозер»")])),
    ("bonnet_dozer", (("Work Lamps", "Рабочие фары"), [
        ("Standard", "Стандартные"), ("Canopy Lamp Bar", "Балка с фарами на навесе")])),
    ("exhaust_dozer", (None, [
        ("Standard Stack", "Стандартная труба"), ("Tall Chrome Stack", "Высокая хромированная труба")])),
    ("livery_dozer", (("Livery", "Оформление"), [
        ("None", "Нет"), ("Black Hood", "Чёрный капот"), ("Hazard Chevrons", "Сигнальные шевроны"), ("Contractor Stripes", "Полосы подрядчика")])),
    ("engine_coupe", (None, [
        ("Standard 3.0 16V", "Стандартный 3.0 16V"), ("Stage 1: Chip & Exhaust", "Ступень 1: чип и выпуск"), ("Stage 2: Ported Head & Cams", "Ступень 2: головка и распредвалы"),
        ("Stage 3: 3.2 Stroker", "Ступень 3: 3.2 строкер"), ("Stage 4: Race Build", "Ступень 4: гоночный")])),
    ("engine_saloon", (None, [
        ("Standard 2.0 8V", "Стандартный 2.0 8V"), ("Stage 1: Chip & Cam", "Ступень 1: чип и распредвал"), ("Stage 2: 2.3-16 Head", "Ступень 2: головка 2.3-16"),
        ("Stage 3: 2.5-16 Evolution", "Ступень 3: 2.5-16 Evolution"), ("Stage 4: Race Build", "Ступень 4: гоночный")])),
    ("engine_pickup", (None, [
        ("Standard 5.9 Magnum V8", "Стандартный 5.9 Magnum V8"), ("Stage 1: Intake & Tune", "Ступень 1: впуск и настройка"), ("Stage 2: Headers & Cam", "Ступень 2: коллекторы и распредвал"),
        ("Stage 3: 6.6 Stroker", "Ступень 3: 6.6 строкер"), ("Stage 4: Race Build", "Ступень 4: гоночный")])),
    ("front_bumper_offroad", (None, [
        ("Standard", "Стандартный"), ("Bull Bar", "Кенгурятник"), ("Winch Bumper", "Силовой бампер с лебёдкой"), ("Pre-Runner Bar & Lamps", "Дуга с фарами")])),
    ("rear_bumper_offroad", (None, [
        ("Standard", "Стандартный"), ("Tow Hitch & Step Bar", "Фаркоп и подножка"), ("Steel Recovery Bumper", "Силовой задний бампер")])),
    ("skirts_offroad", (("Side Steps", "Подножки"), [
        ("None", "Нет"), ("Chrome Nerf Bars", "Хромированные трубы"), ("Rock Sliders & Fender Flares", "Силовые пороги и расширители")])),
    ("spoiler_offroad", (("Bed", "Кузов"), [
        ("Empty", "Пустой"), ("Roll Bar & Lamps", "Дуга с фарами"), ("Tonneau Cover", "Крышка кузова"), ("Expedition Rack & Spare", "Экспедиционная рама с запаской")])),
    ("wheels_offroad", (None, [
        ("Standard Alloys", "Стандартные"), ("Trail 5-Spoke", "Trail, 5 спиц"), ("Wire Mesh", "Сетчатые"),
        ("Deep-Dish Steel", "Стальные с полкой"), ("Turbine", "Турбина"), ("Desert 8-Spoke", "Desert, 8 спиц")])),
    ("exhaust_offroad", (None, [
        ("Standard", "Стандартный"), ("Cat-Back Sport", "Спортивный глушитель"), ("Twin Tailpipes", "Двойной выхлоп"), ("Chrome Bed Stacks", "Хромированные трубы в кузове")])),
    ("suspension_offroad", (None, [
        ("Standard", "Стандартная"), ("Levelling Kit", "Выравнивающий комплект"), ("3-inch Lift", "Лифт 3 дюйма"),
        ("5-inch Lift", "Лифт 5 дюймов"), ("Long-Travel Desert Kit", "Длинноходная подвеска")])),
    ("tyres_offroad", (None, [
        ("Standard", "Стандартные"), ("All-Terrain", "Вездеходные"), ("Mud-Terrain", "Грязевые"), ("Street", "Шоссейные")])),
    ("armour_offroad", (None, [
        ("None", "Нет"), ("Skid Plates", "Защита днища"), ("Frame Braces", "Усиление рамы"), ("Roll Cage", "Каркас безопасности")])),
])

PAINTS = OrderedDict([
    ("mars_red", ("Mars Red", "Красный «Марс»")), ("alpine_white", ("Alpine White", "Альпийский белый")), ("black", ("Black", "Чёрный")),
    ("diamond_silver", ("Diamond Silver", "Серебристый")), ("graphite", ("Graphite", "Графит")), ("royal_blue", ("Royal Blue", "Королевский синий")),
    ("miami_blue", ("Miami Blue", "Голубой «Майами»")), ("racing_green", ("Racing Green", "Гоночный зелёный")), ("lime", ("Lime", "Лайм")),
    ("jazz_yellow", ("Jazz Yellow", "Жёлтый «Джаз»")), ("tornado_orange", ("Tornado Orange", "Оранжевый «Торнадо»")), ("burgundy", ("Burgundy", "Бордовый")),
    ("violet", ("Violet", "Фиолетовый")), ("hot_pink", ("Hot Pink", "Розовый")), ("teal", ("Teal", "Бирюзовый")), ("bronze", ("Bronze", "Бронзовый")),
    ("sand", ("Sand", "Песочный")), ("midnight", ("Midnight", "Полночь")), ("ice_blue", ("Ice Blue", "Ледяной голубой")), ("acid_green", ("Acid Green", "Кислотный зелёный")),
])

MISC = OrderedDict([
    ("block.golfgti.customs_workbench", ("Customs Workbench", "Верстак тюнинг-ателье")),
    ("block.golfgti.customs_floor", ("Workshop Bay Floor", "Пол мастерской")),
    ("block.golfgti.customs_sign", ("Customs Neon Sign", "Неоновая вывеска ателье")),
    ("golfgti.customs.title", ("GOLF CUSTOMS", "GOLF CUSTOMS")),
    ("golfgti.customs.back", ("Back", "Назад")),
    ("golfgti.customs.slot.presets", ("Tuning Packages", "Готовые пакеты")),
    ("golfgti.customs.preset.street", ("Street", "Городской")),
    ("golfgti.customs.preset.rally", ("Rally / Off-Road", "Ралли / бездорожье")),
    ("golfgti.customs.preset.track", ("Track", "Трековый")),
    ("golfgti.customs.preset.show", ("Show", "Шоу")),
    ("golfgti.customs.preset.sleeper", ("Sleeper", "Спящий")),
    ("golfgti.customs.hint", ("Enter: buy  \u2022  Esc: back  \u2022  Drag: turn the car", "Enter: купить  \u2022  Esc: назад  \u2022  Мышь: повернуть")),
    ("golfgti.customs.free", ("On the house", "За счёт заведения")),
    ("golfgti.customs.emeralds", ("%s emeralds", "Изумрудов: %s")),
    ("golfgti.customs.stat.speed", ("Top Speed", "Скорость")),
    ("golfgti.customs.stat.acceleration", ("Acceleration", "Разгон")),
    ("golfgti.customs.stat.braking", ("Braking", "Тормоза")),
    ("golfgti.customs.stat.handling", ("Handling", "Управляемость")),
    ("golfgti.customs.stat.offroad", ("Off-Road", "Бездорожье")),
    ("golfgti.msg.customs_no_car", ("Park a vehicle the workshop takes in within reach of the workbench", "Поставьте рядом с верстаком машину, которую принимает ателье")),
    ("golfgti.msg.customs_golf_only", ("The workshop has no parts for this vehicle", "Для этой машины в ателье нет деталей")),
    ("golfgti.msg.customs_wreck", ("Put out the fire and set it on its wheels first", "Сначала потушите машину и поставьте её на колёса")),
    ("golfgti.msg.customs_moving", ("Stop the car first", "Сначала остановите машину")),
    ("golfgti.msg.customs_short", ("That takes %s emeralds", "Нужно изумрудов: %s")),
    ("subtitles.golfgti.customs_ui", ("Workshop menu", "Меню ателье")),
    ("subtitles.golfgti.customs_work", ("Workshop at work", "Работа в ателье")),
    ("subtitles.golfgti.customs_shutter", ("Workshop shutter rattles", "Гремит рольставня")),
    ("subtitles.golfgti.turbo", ("Turbo whistles", "Свист турбины")),
    ("subtitles.golfgti.exhaust_pop", ("Exhaust pops", "Хлопки в выхлопе")),
])

SOUNDS = OrderedDict([
    ("customs_open", ("customs_shutter", 24)), ("customs_close", ("customs_shutter", 24)),
    ("customs_nav", (None, 0)), ("customs_select", (None, 0)), ("customs_back", (None, 0)), ("customs_buy", (None, 0)), ("customs_deny", (None, 0)),
    ("customs_spray", ("customs_work", 24)), ("customs_wrench", ("customs_work", 32)), ("customs_ratchet", ("customs_work", 24)),
    ("customs_weld", ("customs_work", 32)), ("customs_lift", ("customs_work", 24)), ("customs_dyno", ("customs_work", 40)),
    ("customs_neon", ("customs_work", 16)), ("customs_ambience", (None, 0)),
    ("turbo_spool", ("turbo", 32)), ("turbo_blowoff", ("turbo", 32)), ("exhaust_pop", ("exhaust_pop", 40)),
    ("horn_sport", ("horn", 64)), ("horn_truck", ("horn", 80)), ("horn_classic", ("horn", 64)),
])


def entries(lang):
    out = OrderedDict()
    for key, names in MISC.items():
        out[key] = names[lang]
    for slot, (en, ru, options) in SLOTS.items():
        out["golfgti.customs.slot." + slot] = (en, ru)[lang]
        for i, option in enumerate(options or ()):
            out["golfgti.customs.%s.%d" % (slot, i)] = option[lang]
    for key, (name, options) in VARIANTS.items():
        if name:
            out["golfgti.customs.slot." + key] = name[lang]
        for i, option in enumerate(options):
            out["golfgti.customs.%s.%d" % (key, i)] = option[lang]
    for key, names in PAINTS.items():
        out["golfgti.customs.paint." + key] = names[lang]
    return out


def main():
    for lang, name in enumerate(("en_us", "ru_ru")):
        path = os.path.join(ASSETS, "lang", name + ".json")
        with open(path, encoding="utf-8") as src:
            table = json.load(src, object_pairs_hook=OrderedDict)
        for key, value in entries(lang).items():
            table[key] = value
        with open(path, "w", encoding="utf-8") as out:
            json.dump(table, out, ensure_ascii=False, indent=2)
            out.write("\n")
    path = os.path.join(ASSETS, "sounds.json")
    with open(path, encoding="utf-8") as src:
        sounds = json.load(src, object_pairs_hook=OrderedDict)
    for name, (subtitle, reach) in SOUNDS.items():
        entry = OrderedDict()
        if subtitle:
            entry["subtitle"] = "subtitles.golfgti." + subtitle
        entry["sounds"] = [OrderedDict([("name", "golfgti:" + name), ("attenuation_distance", reach)])] if reach else ["golfgti:" + name]
        sounds.setdefault(name, entry)
    with open(path, "w", encoding="utf-8") as out:
        out.write("{\n")
        out.write(",\n".join("  %s: %s" % (json.dumps(k), json.dumps(v, ensure_ascii=False)) for k, v in sounds.items()))
        out.write("\n}\n")


if __name__ == "__main__":
    main()
