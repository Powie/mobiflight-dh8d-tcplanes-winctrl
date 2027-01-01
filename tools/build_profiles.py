"""Erzeugt die MobiFlight-Projekte fuer die DH8D-fs (tcplanes) auf WinCtrl FCU / EFIS / MCDU.

    python tools/build_profiles.py                              erzeugen und pruefen
    python tools/build_profiles.py --source <DH8D-fs-Checkout>  zusaetzlich alle L:Vars
                                                                gegen den Quelltext pruefen

Alle Varianten entstehen aus derselben Tabelle. Die GUIDs sind fest (uuid5),
damit erneutes Erzeugen nur echte Aenderungen zeigt.
"""
import argparse
import json
import os
import re
import sys
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent
MOBIFLIGHT = Path(os.environ.get("MOBIFLIGHT_DIR") or Path(os.environ.get("LOCALAPPDATA", ".")) / "MobiFlight/MobiFlight Connector")
NS = uuid.UUID("7a0f6f0e-3c52-4c1e-9a55-d8d8d8d8d8d8")

# Dateiname -> (Controller-Name, neutrale Seriennummer, EFIS-Seiten).
# MobiFlight bindet das angeschlossene Geraet ueber den Namen automatisch.
VARIANTS = {
    "DH8D FCU": ("WINCTRL 32 FCU", "JS-WINCTRL-32-FCU-0001", ()),
    "DH8D FCU + EFIS L": ("WINCTRL 32 FCU + 32 EFIS L", "JS-WINCTRL-32-FCU-EFIS-L-0001", (1,)),
    "DH8D FCU + EFIS R": ("WINCTRL 32 FCU + 32 EFIS R", "JS-WINCTRL-32-FCU-EFIS-R-0001", (2,)),
    "DH8D FCU + EFIS L+R": ("WINCTRL 32 FCU + 32 EFIS L + 32 EFIS R", "JS-WINCTRL-32-FCU-EFIS-L-R-0001", (1, 2)),
}
MCDU = ("WINCTRL 32 MCDU CAPTAIN", "JS-WINCTRL-32-MCDU-CAPTAIN-0001")
# MobiFlight oeffnet ein Projekt zur Zeit, daher auch FCU und MCDU zusammen
WITH_MCDU = {"DH8D MCDU": None, "DH8D FCU + EFIS L+R + MCDU": "DH8D FCU + EFIS L+R"}

# Eigene L:Vars des Profils (gehoeren nicht zum Flugzeug)
CRS_MODE = "L:MF_DH8D_CRS_MODE"    # 1 = HDG-Knopf stellt den Kurs
ALT_1000 = "L:MF_DH8D_ALT_1000"    # 1 = ALT-Ring auf 1000
INFO_PAGE = "L:MF_DH8D_INFO_PAGE"  # Infoseite am MCDU (mcdu/dh8d_winwing_cdu.py), ab 0
INFO_PAGES = 3


# ---- RPN-Bausteine -------------------------------------------------------------------
def toggle(lvar):          # rastende Taste: jede Aenderung der Variable ist ein Druck
    return f"(L:{lvar}) ! (>L:{lvar})"


def put(value, lvar):
    return f"{value} (>L:{lvar})"


def turn(lvar, n):         # Klicks addieren, das Flugzeug setzt den Zaehler zurueck
    return f"(L:{lvar}) {abs(n)} {'+' if n > 0 else '-'} (>L:{lvar})"


def when(cond, then, other=None):
    return f"{cond} if{{ {then} }}" + (f" els{{ {other} }}" if other else "")


def any_of(var, *values):
    parts = [f"(L:{var}) {v} ==" for v in values]
    return parts[0] + "".join(f" {p} or" for p in parts[1:])


# ---- Eintraege -----------------------------------------------------------------------
class Tab:
    def __init__(self, label):
        self.label, self.items = label, []

    def guid(self, name):
        return str(uuid.uuid5(NS, f"{self.label}/{name}"))

    def out(self, name, device, rpn, when_zero=(), led=False):
        """Ausgabe. when_zero: Namen anderer Ausgaben, die 0 sein muessen."""
        if led:
            dev = {"Name": device, "Pin": device, "Brightness": 255, "PwmMode": False, "Type": "Output"}
        else:
            dev = {"Name": device, "Address": device, "Lines": [], "Type": "LcdDisplay"}
        item = {
            "Source": {"SimConnectValue": {"UUID": "0", "Value": rpn, "VarType": 2}, "Type": "SimConnectSource"},
            "TestValue": {"type": 1, "Float64": 1.0},
            "Device": dev,
            "GUID": self.guid("out/" + name),
            "Active": True,
            "Name": name,
            "Type": "OutputConfigItem",
        }
        if when_zero:
            item["Preconditions"] = [
                {"Type": "config", "Ref": self.guid("out/" + w), "Operand": "=", "Value": "0", "Logic": "and", "Active": True}
                for w in when_zero]
        self.items.append(item)

    def led(self, name, device, rpn):
        self.out(name, device, rpn, led=True)

    def key(self, name, button, press, release=None, hold=None):
        action = lambda c: {"Command": c, "PresetId": "0", "Type": "MSFS2020CustomInputAction"}
        b = {"onPress": action(press)}
        if release:
            b["onRelease"] = action(release)
        if hold:
            b["onHold"] = action(hold)   # einmal nach HoldDelay
        b.update(LongReleaseDelay=350, HoldDelay=350, RepeatDelay=0)
        self.items.append({
            "button": b,
            "Device": {"Type": "Button", "Name": f"Button {button}"},
            "GUID": self.guid("in/" + name),
            "Active": True,
            "Name": name,
            "Type": "InputConfigItem",
        })

    def hold(self, name, button, lvar):   # Taste mit Druck und Loslassen
        self.key(name, button, put(1, lvar), put(0, lvar))


# ---- FCU -----------------------------------------------------------------------------
def fcu():
    t = Tab("FCU")
    coupled = lambda left, right: when("(L:DH8D_AFCS_CPL) 0 ==", left, right)
    crs_or_hdg = lambda crs, hdg: when(f"({CRS_MODE}) 0 ==", hdg, crs)

    # Anzeigen. VERT: 3 = IAS, 4 = VS (enum VertMode in afcs.h)
    obs1, obs2 = "(A:NAV OBS:1, degrees)", "(A:NAV OBS:2, degrees)"
    course = coupled(when("(L:DH8D_NAV_SRC1) 1 ==", obs2, obs1), when("(L:DH8D_NAV_SRC2) 0 ==", obs1, obs2))
    t.out("SPD Striche", "Speed Dashes On/Off", "(L:DH8D_FMA_VERT) 3 !=")
    t.out("SPD Istwert (IAS-Modus)", "Speed Value", "(A:AIRSPEED INDICATED, knots) near", ["SPD Striche"])
    t.out("SPD Punkt aus", "Speed Dot", "(L:DH8D_FMA_VERT) 0 *")
    t.out("MACH aus", "Mach Mode On/Off", "(L:DH8D_FMA_VERT) 0 *")
    t.out("HDG / CRS Wert", "Heading Value",
          crs_or_hdg(course, "(A:AUTOPILOT HEADING LOCK DIR, degrees)") + " near 360 %")
    t.out("HDG Striche aus", "Heading Dashes On/Off", "(L:DH8D_FMA_LAT) 0 *")
    t.out("HDG Punkt (LNAV)", "Heading Dot", "(L:DH8D_FMA_LAT) 10 ==")
    # 100 = HDG + V/S, 110 = TRK + V/S: nur das Kurslabel wechselt, das V/S-Fenster bleibt
    t.out("TRK-Label (Kursbetrieb)", "TRK Mode On/Off", f"({CRS_MODE}) 10 * 100 +")
    t.out("ALT Wert", "Altitude Value", "(A:AUTOPILOT ALTITUDE LOCK VAR, feet) 100 / near 100 *")
    t.out("ALT Punkt (ALT SEL)", "Altitude Dot", "(L:DH8D_FMA_VERT_ARM) 1 & 0 != (L:DH8D_FMA_VERT) 6 == or")
    t.out("V/S Striche", "VS Dashes On/Off", "(L:DH8D_FMA_VERT) 4 !=")
    t.out("V/S Istwert (VS-Modus)", "VS Value", "(A:VERTICAL SPEED, feet per minute) 100 / near 100 *", ["V/S Striche"])
    t.out("LCD Helligkeit", "LCD Percentage", "(L:DH8D_V_L_ESS) 18 > (L:DH8D_V_R_ESS) 18 > or 100 *")

    # LEDs (aktiv oder armed)
    t.led("LED AP", "AP1", "(L:DH8D_AP_ENGAGED)")
    t.led("LED HSI SEL rechts", "AP2", "(L:DH8D_AFCS_CPL)")
    t.led("LED YD", "ATHR", "(L:DH8D_YD_ENGAGED)")
    t.led("LED NAV", "LOC", any_of("DH8D_FMA_LAT", 5, 6, 8, 10) + " " + any_of("DH8D_FMA_LAT_ARM", 5, 8) + " or")
    t.led("LED APPR", "APPR", any_of("DH8D_FMA_LAT", 7, 12) + " (L:DH8D_FMA_LAT_ARM) 7 == or"
          " (L:DH8D_FMA_VERT) 7 == or (L:DH8D_FMA_VERT_ARM) 2 & 0 != or")
    t.led("LED BC", "EXPED", "(L:DH8D_FMA_LAT) 9 == (L:DH8D_FMA_LAT_ARM) 9 == or")

    # Tasten
    t.key("SPD/MACH = STBY", 1, toggle("DH8D_FG_STBY"))
    t.key("LOC = NAV", 2, toggle("DH8D_FG_NAV"))
    t.key("HDG/TRK = Knopf HDG <-> CRS", 3, f"({CRS_MODE}) ! (>{CRS_MODE})")
    t.key("AP1 = AP", 4, toggle("DH8D_FG_AP"))
    t.key("AP2 = HSI SEL", 5, toggle("DH8D_FG_CPL"))
    t.key("A/THR = YD", 6, toggle("DH8D_FG_YD"))
    t.key("EXPED = BC", 7, toggle("DH8D_FG_BC"))
    t.hold("METRIC = AP DISC", 8, "DH8D_AP_DISC1")
    t.key("APPR = APPR", 9, toggle("DH8D_FG_APPR"))

    # SPD: Pitch Wheel nur im IAS-Modus (Wheel + = Nase runter = schneller)
    t.key("SPD -", 10, when("(L:DH8D_FMA_VERT) 3 ==", turn("DH8D_PITCH_WHEEL_INC", -1)))
    t.key("SPD +", 11, when("(L:DH8D_FMA_VERT) 3 ==", turn("DH8D_PITCH_WHEEL_INC", 1)))
    t.key("SPD ziehen = IAS", 13, toggle("DH8D_FG_IAS"))

    for name, button, n in (("HDG/CRS -", 14, -1), ("HDG/CRS +", 15, 1)):
        t.key(name, button, crs_or_hdg(coupled(turn("DH8D_CRS1_INC", n), turn("DH8D_CRS2_INC", n)), turn("DH8D_HDG_INC", n)))
    t.key("HDG/CRS druecken = Sync", 16,
          crs_or_hdg(coupled(put(1, "DH8D_CRS1_PUSH"), put(1, "DH8D_CRS2_PUSH")), put(1, "DH8D_HDG_PUSH")))
    t.key("HDG ziehen = HDG", 17, toggle("DH8D_FG_HDG"))

    # ALT: 1000er-Schritte auf volle Tausend, gleiche Grenzen wie im Flugzeug
    alt = "(A:AUTOPILOT ALTITUDE LOCK VAR, feet) 100 / near 10 /"
    t.key("ALT -", 18, when(f"({ALT_1000}) 0 ==", turn("DH8D_ALT_SEL_INC", -1),
                            f"{alt} ceil 1 - 1000 * 0 max (>K:AP_ALT_VAR_SET_ENGLISH)"))
    t.key("ALT +", 19, when(f"({ALT_1000}) 0 ==", turn("DH8D_ALT_SEL_INC", 1),
                            f"{alt} flr 1 + 1000 * 27000 min (>K:AP_ALT_VAR_SET_ENGLISH)"))
    t.hold("ALT druecken = VNAV", 20, "DH8D_FG_VNAV")
    t.hold("ALT ziehen = ALT SEL", 21, "DH8D_FG_ALTSEL")
    t.key("ALT Ring 100", 26, f"0 (>{ALT_1000})")
    t.key("ALT Ring 1000", 27, f"1 (>{ALT_1000})")

    # V/S: im IAS-Modus gesperrt, sonst wuerde der Knopf die Geschwindigkeit stellen
    t.key("V/S -", 22, when("(L:DH8D_FMA_VERT) 3 !=", turn("DH8D_PITCH_WHEEL_INC", 1)))
    t.key("V/S +", 23, when("(L:DH8D_FMA_VERT) 3 !=", turn("DH8D_PITCH_WHEEL_INC", -1)))
    t.key("V/S druecken = ALT", 24, toggle("DH8D_FG_ALT"))
    t.key("V/S ziehen = VS", 25, toggle("DH8D_FG_VS"))
    return t


# ---- EFIS ----------------------------------------------------------------------------
def efis(n):
    side, base = ("Left", 33) if n == 1 else ("Right", 65)
    t = Tab("EFIS L" if n == 1 else "EFIS R")
    std, inch = f"DH8D_BARO_STD{n}", f"DH8D_BARO_IN{n}"

    t.out("Baro inHg", f"inHg Mode On/Off {side}", f"(L:{inch}) 0 >")
    t.out("Baro STD", f"STD Mode On/Off {side}", f"(L:{std}) 0 >")
    t.out("Baro Wert hPa", f"hPa Value {side}", f"(L:DH8D_BARO_HPA{n}) near", ["Baro STD", "Baro inHg"])
    # Der Treiber schneidet nach zwei Stellen ab, daher + 0.001
    t.out("Baro Wert inHg", f"inHg Value {side}", f"(L:DH8D_BARO_HPA{n}) 33.8638866667 / 100 * near 100 / 0.001 +", ["Baro STD"])
    t.items[-1]["Preconditions"].append(
        {"Type": "config", "Ref": t.guid("out/Baro inHg"), "Operand": "=", "Value": "1", "Logic": "and", "Active": True})
    t.out("QNH-Label", f"QFE Mode On/Off {side}", f"(L:{std}) 0 *")

    t.led("LED FD (Seite gekoppelt)", f"FD {side}", f"(L:DH8D_LT_FG_HSI_{'L' if n == 1 else 'R'}) 0 >")
    t.led("LED LS (ILS am ND)", f"LS {side}", f"(L:DH8D_MFD{n}_NDILS)")
    t.led("LED CSTR (TERR)", f"CSTR {side}", f"(L:DH8D_MFD{n}_OVL) 2 ==")   # 0 aus, 1 WX, 2 TERR
    t.led("LED WPT (TCAS)", f"WPT {side}", f"(L:DH8D_TCAS_ON{n})")
    t.led("LED VOR.D (Navaids)", f"VORD {side}", any_of(f"DH8D_MFD{n}_DATA", 1, 3))
    t.led("LED ARPT (Airports)", f"ARPT {side}", any_of(f"DH8D_MFD{n}_DATA", 2, 3))

    t.key("FD = Seite koppeln", base, when(f"(L:DH8D_AFCS_CPL) {n - 1} !=", toggle("DH8D_FG_CPL")))
    t.hold("LS = FORMAT", base + 1, f"DH8D_EFCP{n}_FORMAT")
    t.hold("CSTR = WX/TERR", base + 2, f"DH8D_EFCP{n}_WX")
    t.hold("WPT = TCAS", base + 3, f"DH8D_EFCP{n}_TCAS")
    for i, name in enumerate(("VOR.D", "NDB", "ARPT")):
        t.hold(f"{name} = DATA", base + 4 + i, f"DH8D_EFCP{n}_DATA")

    t.key("Baro druecken = QNH", base + 7, when(f"(L:{std}) 1 ==", put(1, f"DH8D_BARO{n}_PUSH")))
    t.key("Baro ziehen = STD", base + 8, when(f"(L:{std}) 0 ==", put(1, f"DH8D_BARO{n}_PUSH")))
    t.key("Baro -", base + 9, turn(f"DH8D_BARO{n}_INC", -1))
    t.key("Baro +", base + 10, turn(f"DH8D_BARO{n}_INC", 1))
    t.key("Baro Einheit inHg", base + 11, put(1, inch))
    t.key("Baro Einheit hPa", base + 12, put(0, inch))

    # MFD-Format und Kartenart. PFD und ENG liegen links und rechts gespiegelt (kFmt in afcs.cpp).
    # Beim Wechsel auf NAV stellt das Flugzeug im naechsten Frame selbst auf ARC. Deshalb prueft erst
    # onHold (350 ms spaeter) die Kartenart (MFDn_PAGE: 0 = ARC, 1 = 360 Grad) und drueckt bei Bedarf FORMAT.
    # Der Druck ist ein neuer Zeitstempel in P_EFCPn_FORMAT, negativ = schon losgelassen, wie beim Klick im Cockpit.
    fmt_key = f"0 (E:ABSOLUTE TIME, seconds) - (>L:DH8D_P_EFCP{n}_FORMAT)"
    for i, (knob, shows, stops, wrong) in enumerate((
            ("LS", "PFD", (0, 3), None), ("VOR", "ENG", (3, 0), None), ("NAV", "Karte 360", (1, 1), 0),
            ("ARC", "Karte ARC", (1, 1), 1), ("PLAN", "SYS", (2, 2), None))):
        t.key(f"ND {knob} = MFD {shows}", base + 13 + i, put(stops[n - 1], f"DH8D_MFD{n}_FMT"),
              hold=None if wrong is None else when(f"(L:DH8D_MFD{n}_PAGE) {wrong} ==", fmt_key))
    for i, nm in enumerate((10, 20, 40, 80, 160, 240)):
        t.key(f"Range {nm} NM", base + 18 + i, put(i, f"DH8D_EFCP{n}_RANGE"))

    # Bearing-Quellen: 0 OFF, 1 VOR, 2 ADF, 3 FMS, 4 AUX; Knopf 1 zaehlt rueckwaerts (kL / kR in afcs.cpp)
    order = ("ADF", "OFF", "VOR") if n == 1 else ("VOR", "OFF", "ADF")
    code = {"OFF": 0, "VOR": 1, "ADF": 2}
    for i, src in enumerate(order):
        t.key(f"NAV1 {src} = Bearing 1", base + 24 + i, put(4 - code[src], f"DH8D_EFCP{n}_BRG1"))
        t.key(f"NAV2 {src} = Bearing 2", base + 27 + i, put(code[src], f"DH8D_EFCP{n}_BRG2"))
    return t


# ---- MCDU: Tasten des FMS 1 ----------------------------------------------------------
def mcdu():
    t = Tab("MCDU")

    def fms(button, label, key):
        """Wie ein Klick im Cockpit: 1 = gedrueckt, -1 = losgelassen, dazu der Zeitstempel fuer Ton und Animation."""
        cmd = f"L:DH8C_dh8_custom_fms_{key}"
        stamp = f"L:DH8D_P_FMS1_{key.upper()}"
        t.key(f"{label} = FMS {key.upper()}", button,
              f"1 (>{cmd}) (E:ABSOLUTE TIME, seconds) (>{stamp})",
              f"({cmd}) 0 > if{{ -1 (>{cmd}) }} ({stamp}) abs -1 * (>{stamp})")

    for i in range(5):
        fms(1 + i, f"LSK {i + 1}L", f"lsk_l{i + 1}")
        fms(7 + i, f"LSK {i + 1}R", f"lsk_r{i + 1}")
    for button, label, key in (
            (13, "DIR", "dto"), (14, "PROG", "nav"), (15, "PERF", "perf"), (17, "DATA", "data"),
            (20, "F-PLN", "fpl"), (21, "RAD NAV", "tune"), (22, "FUEL PRED", "fuel"), (23, "SEC F-PLN", "vnav"),
            (24, "ATC COMM", "msg"), (25, "MCDU MENU", "menu"), (26, "DIM", "pwr_dim"), (27, "AIRPORT", "list"),
            (29, "Pfeil links", "prev"), (31, "Pfeil rechts", "next"),
            (44, "+/-", "plus_minus"), (71, "/", "plus_minus"), (73, "OVFY", "enter"), (74, "CLR", "back")):
        fms(button, label, key)
    for i, digit in enumerate("123456789"):
        fms(33 + i, digit, f"key_{digit}")
    fms(43, "0", "key_0")
    for i in range(26):
        fms(45 + i, chr(65 + i), f"key_{chr(65 + i)}")
    t.key("Pfeil hoch = Infoseite zurueck", 30, f"({INFO_PAGE}) {INFO_PAGES - 1} + {INFO_PAGES} % (>{INFO_PAGE})")
    t.key("Pfeil runter = Infoseite weiter", 32, f"({INFO_PAGE}) 1 + {INFO_PAGES} % (>{INFO_PAGE})")
    return t


# ---- Projekt -------------------------------------------------------------------------
def project(name):
    base = WITH_MCDU.get(name, name)
    tabs = []
    if base:
        ctrl, serial, sides = VARIANTS[base]
        tabs += [((ctrl, serial), t) for t in [fcu()] + [efis(n) for n in sides]]
    if name in WITH_MCDU:
        tabs.append((MCDU, mcdu()))
    for (ctrl, serial), t in tabs:
        for i in t.items:
            i["Controller"] = {"Name": ctrl, "Serial": serial}
    tabs = [t for _, t in tabs]
    return {
        "Name": name,
        "ConfigFiles": [{"Label": t.label, "FileName": None, "ReferenceOnly": False, "EmbedContent": True, "ConfigItems": t.items}
                        for t in tabs],
        "Sim": "msfs",
        "Aircraft": [],
        "Features": {"FSUIPC": False, "ProSim": False},
        "_version": "0.11",
    }


def lvars(proj):
    return set(re.findall(r"L:(DH8[CD]_\w+)", json.dumps(proj)))


def simwatcher_yaml():
    """Variablenliste fuer SimWatcher: alles, was das groesste Profil liest oder schreibt."""
    proj = project("DH8D FCU + EFIS L+R")
    rows = ["# Erzeugt von tools/build_profiles.py - nicht von Hand aendern.", "vars:"]
    avars = sorted(set(re.findall(r"\(A:([^,()]+), ([^()]+)\)", json.dumps(proj))))
    for name, unit, label in [(a, u, a) for a, u in avars] + [(f"L:{v}", "number", v) for v in sorted(lvars(proj))]:
        rows += [f'  - name: "{name}"', f"    unit: {unit}", f'    label: "{label}"']
    return "\n".join(rows) + "\n"


# ---- Pruefung ------------------------------------------------------------------------
FCU_DEV = {"Speed Value", "Mach Mode On/Off", "Speed Dashes On/Off", "Speed Dot", "Heading Value", "Heading Dashes On/Off",
           "Heading Dot", "Altitude Value", "Altitude Dot", "VS Value", "VS Dashes On/Off", "TRK Mode On/Off", "LCD Percentage",
           "LOC", "AP1", "AP2", "ATHR", "APPR", "EXPED"}
EFIS_DEV = ("hPa Value", "inHg Value", "inHg Mode On/Off", "STD Mode On/Off", "QFE Mode On/Off",
            "FD", "LS", "CSTR", "WPT", "VORD", "NDB", "ARPT")
DEFS = {(): "winwing_fcu", (1,): "winwing_fcu_efisl", (2,): "winwing_fcu_efisr", (1, 2): "winwing_fcu_efisl_efisr"}


def rpn_error(code):
    """Klammern und Stapelbilanz grob simulieren (if/els-Zweige einzeln)."""
    tok = re.findall(r"\([^()]*\)|if\{|els\{|\}|[^\s]+", code)
    binary = {"+", "-", "*", "/", "%", "==", "!=", ">", "<", "or", "and", "&", "min", "max"}
    unary = {"!", "near", "flr", "ceil", "abs"}

    def run(i, depth):
        while i < len(tok):
            x = tok[i]
            if x == "}":
                return i, depth
            if x == "if{":
                depth -= 1
                i, a = run(i + 1, depth)
                b = depth
                if i + 1 < len(tok) and tok[i + 1] == "els{":
                    i, b = run(i + 2, depth)
                if a != b:
                    raise ValueError("Zweige ungleich")
                depth = a
            elif x.startswith("(>"):
                depth -= 1
            elif x.startswith("(") or re.fullmatch(r"-?\d+(\.\d+)?", x):
                depth += 1
            elif x in binary:
                if depth < 2:
                    raise ValueError("Stapel leer bei " + x)
                depth -= 1
            elif x in unary:
                if depth < 1:
                    raise ValueError("Stapel leer bei " + x)
            else:
                raise ValueError("unbekannt: " + x)
            if depth < 0:
                raise ValueError("Stapel leer")
            i += 1
        return i, depth
    try:
        i, depth = run(0, 0)
        return depth if i == len(tok) else "Klammer"
    except ValueError as e:
        return str(e)


def check(name, proj, joysticks, source):
    err = []
    base = WITH_MCDU.get(name, name)
    ctrl, _, sides = VARIANTS[base] if base else (None, None, ())
    items = [i for c in proj["ConfigFiles"] for i in c["ConfigItems"]]
    guids = [i["GUID"] for i in items]
    if len(set(guids)) != len(guids):
        err.append("GUID doppelt")
    allowed = FCU_DEV | {f"{d} {s}" for n, s in ((1, "Left"), (2, "Right")) if n in sides for d in EFIS_DEV}
    defs = {ctrl: DEFS[sides]} if base else {}
    if name in WITH_MCDU:
        defs[MCDU[0]] = "winwing_mcdu_captain"
    buttons = {}
    if joysticks:
        for c, file in defs.items():
            d = json.loads((joysticks / (file + ".joystick.json")).read_text(encoding="utf-8-sig"))
            buttons[c] = {f"Button {i['Id']}" for i in d["Inputs"]}
    used = []
    for i in items:
        for p in i.get("Preconditions", []):
            if p["Ref"] not in guids:
                err.append(f"{i['Name']}: Verweis fehlt")
        if i["Type"] == "OutputConfigItem":
            if i["Device"]["Name"] not in allowed:
                err.append(f"{i['Name']}: Anzeige {i['Device']['Name']}")
            codes = [(i["Source"]["SimConnectValue"]["Value"], 1)]
        else:
            used.append((i["Controller"]["Name"], i["Device"]["Name"]))
            codes = [(i["button"][k]["Command"], 0) for k in ("onPress", "onRelease", "onHold") if k in i["button"]]
        for code, want in codes:
            if (got := rpn_error(code)) != want:
                err.append(f"{i['Name']}: RPN {got!r}: {code}")
    if len(set(used)) != len(used):
        err.append("Taste doppelt belegt")
    for c, known in buttons.items():
        mine = {b for cc, b in used if cc == c}
        err += [f"{b} gibt es an {c} nicht" for b in mine - known]
        print(f"  {c}, frei: {', '.join(sorted(known - mine, key=lambda b: int(b.split()[1]))) or '-'}")
    if source:
        text = "".join(p.read_text(encoding="utf-8", errors="replace") for p in (source / "native/src").rglob("*") if p.is_file())
        err += [f"{v} nicht im Quelltext" for v in sorted(lvars(proj)) if f'"{v}"' not in text]
    return err, len(items)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, help="Checkout von tcplanes/DH8D-fs")
    ap.add_argument("--joysticks", type=Path, default=MOBIFLIGHT / "Joysticks/winwing", help="Joystick-Definitionen von MobiFlight")
    a = ap.parse_args()
    joy = a.joysticks if a.joysticks.is_dir() else None
    if not joy:
        print("Joystick-Definitionen nicht gefunden: Tastennummern ungeprueft")
    bad = False
    for name in [*VARIANTS, *WITH_MCDU]:
        proj = project(name)
        print(name)
        err, n = check(name, proj, joy, a.source)
        for e in err:
            print("  FEHLER", e)
        bad |= bool(err)
        if not err:
            (OUT / f"{name}.mfproj").write_text(json.dumps(proj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print(f"  ok, {n} Eintraege")
    if not bad:
        (OUT / "simwatcher-dh8d.yaml").write_text(simwatcher_yaml(), encoding="utf-8", newline="\n")
    sys.exit(bad)


if __name__ == "__main__":
    main()
