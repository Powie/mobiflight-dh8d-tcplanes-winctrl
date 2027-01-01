# DH8D-fs (tcplanes): MobiFlight-Profile für WinCtrl / WinWing FCU, EFIS und MCDU

![Titelbild](media/cover.png)

Profile für die [DH8D-fs](https://github.com/tcplanes/DH8D-fs), erstellt nach dem Quelltext von RC-12.3.

**Version 0.9.0** ([Änderungen](CHANGELOG.md))

> **Stand:** gebaut und gegen den Quelltext geprüft. Der vollständige Test am Gerät und im Flug steht noch aus, siehe [Testliste](#testliste).

| Gerät | Datei |
|---|---|
| FCU | `DH8D FCU.mfproj` |
| FCU + EFIS links | `DH8D FCU + EFIS L.mfproj` |
| FCU + EFIS rechts | `DH8D FCU + EFIS R.mfproj` |
| FCU + EFIS links und rechts | `DH8D FCU + EFIS L+R.mfproj` |
| MCDU (Captain) | `DH8D MCDU.mfproj` |
| FCU + EFIS links und rechts + MCDU | `DH8D FCU + EFIS L+R + MCDU.mfproj` |

## Installation

1. Dieses Repository über *Code → Download ZIP* laden und entpacken.
1. MobiFlight 11.4 oder neuer starten. Die Geräte müssen angeschlossen sein.
1. Die passende Datei über *File → Open* öffnen. MobiFlight ordnet dein Gerät normalerweise selbst zu, sonst fragt es nach.
1. Flugzeug laden, Strom einschalten, in MobiFlight *Run* drücken.

SimAppPro sollte die FCU nicht gleichzeitig ansteuern.

## Belegung auf einen Blick

![Tastenbelegung](media/mapping.png)

Vom Cockpit aus gesehen:

![Bedienteile im Cockpit und die passenden WinCtrl-Tasten](media/cockpit.png)

## FCU

| Bedienung | Funktion im Flugzeug | LED / Anzeige |
|---|---|---|
| AP1 | AP | AP eingeschaltet |
| AP2 | HSI SEL (gekoppelte Seite wechseln) | an = rechts gekoppelt |
| A/THR | YD | YD eingeschaltet |
| LOC | NAV | VOR, LOC oder LNAV aktiv oder armed |
| APPR | APPR | Anflug oder Gleitpfad aktiv oder armed |
| EXPED | BC | Back Course aktiv oder armed |
| SPD/MACH | STBY (alle Modi löschen) | |
| METRIC | AP DISC am Steuerhorn | |
| HDG/TRK | HDG-Knopf zwischen Heading und **Kurs (CRS)** umschalten | Label HDG / TRK |
| HDG drehen | Heading, im Kursbetrieb CRS der gekoppelten Seite | Wert, Punkt = LNAV aktiv |
| HDG drücken | Heading auf aktuellen Kurs; CRS direkt zur Station | |
| HDG ziehen | HDG | |
| SPD drehen | Zielgeschwindigkeit, nur im IAS-Modus | aktuelle IAS, sonst Striche |
| SPD ziehen | IAS | |
| ALT drehen | Höhe in 100 oder 1000 ft (Ring) | Wert, Punkt = ALT SEL armed oder ALT* |
| ALT drücken | VNAV | |
| ALT ziehen | ALT SEL, 1 s halten = aus | |
| V/S drehen | Pitch Wheel, im IAS-Modus gesperrt | aktuelle Steigrate im VS-Modus, sonst Striche |
| V/S drücken | ALT (Höhe halten) | |
| V/S ziehen | VS | |

## EFIS (links und rechts gleich)

| Bedienung | Funktion im Flugzeug | LED |
|---|---|---|
| FD | diese Seite koppeln | Seite gekoppelt |
| LS | FORMAT: kurz = ARC/360°, 1 s halten = ILS | ILS am ND |
| CSTR | WX/TERR: WX → aus → TERR | TERR eingeblendet |
| WPT | TCAS | Verkehr dauerhaft sichtbar |
| VOR.D, NDB, ARPT | DATA: Navaids → Airports → beide → aus | VOR.D = Navaids, ARPT = Airports |
| LS / VOR / NAV / ARC / PLAN (Drehknopf) | MFD: PFD / ENG / Karte 360° / Karte ARC / SYS | |
| Range 10 bis 320 | 10 / 20 / 40 / 80 / 160 / **240** NM | |
| NAV 1, NAV 2 | Bearing 1, Bearing 2: VOR / OFF / ADF | |
| Baro drehen | QNH | |
| Baro ziehen / drücken | STD / zurück auf QNH | |
| inHg / hPa | Einheit am PFD und am EFIS | |

Frei ist nur SPD drücken.

## MCDU

Die Tasten bedienen das **FMS 1** im Cockpit. Den FMS-Bildschirm gibt das Flugzeug nicht nach außen, du liest ihn also weiter im Cockpit. Das MCDU zeigt stattdessen eine eigene Infoseite.

| Taste am MCDU | FMS der DH8D |
|---|---|
| Zeilentasten 1 bis 5 | Zeilentasten 1 bis 5 (Zeile 6 ist frei) |
| DIR / PROG / PERF / DATA | DTO / NAV / PERF / DATA |
| F-PLN / RAD NAV / FUEL PRED | FPL / TUNE / FUEL |
| SEC F-PLN / ATC COMM / MCDU MENU | VNAV / MSG / MENU |
| AIRPORT | LIST |
| Pfeil links / rechts | PREV / NEXT |
| Pfeil hoch / runter | Infoseite wechseln |
| OVFY / CLR | **ENTER** / BACK |
| +/- und / | +/- (das FMS macht daraus je nach Eingabe Minus oder Schrägstrich) |
| DIM | ON/OFF DIM |
| A bis Z, 0 bis 9 | wie beschriftet |

Frei sind Zeile 6, INIT, BRT, Punkt, SP und die beiden leeren Tasten.

### Infoseite starten

1. MobiFlight starten, das MCDU muss angeschlossen sein.
2. `mcdu\start-infoseite.cmd` doppelklicken und das Fenster offen lassen. Die Datei findet MobiFlight selbst, solange es läuft.

| Seite | Inhalt |
|---|---|
| 1 FMS NAV | FMS-Modus, Nummer des nächsten Wegpunkts, Distanz, Restzeit, DTK, XTK, VNAV-Ablage, nötige Sinkrate, Distanz zum TOD |
| 2 AFCS | AP, YD, gekoppelte Seite, aktive und armed Modi, HDG, ALT SEL, Baro |
| 3 FLIGHT | UTC, IAS, TAS, GS, Wind, SAT, Kraftstoff, Gewicht |

Namen von Wegpunkten gibt das Flugzeug nicht aus. Ohne Strom bleibt das MCDU dunkel.

## Bekannte Grenzen

- **SPD und V/S zeigen Istwerte, keine Zielwerte.** Das Flugzeug gibt die gewählten Werte nicht nach außen. Das Ziel steht am PFD.
- Die Bearing-Quelle FMS gibt es nur am Knopf im Cockpit.
- NAV SOURCE wird im Cockpit gewählt.
- Die Kartenart (NAV / ARC) schaltet erst nach gut einer Drittelsekunde um, weil das Flugzeug beim Wechsel zur Karte zuerst selbst auf ARC stellt.
- Die Knopfstellung NAV / ARC passt nicht mehr zur Karte, wenn du FORMAT drückst, ILS einschaltest, der Strom wiederkommt oder du im Cockpit umschaltest. Einmal drehen stellt sie wieder her.
- Die Einheit hPa/inHg ist auch eine Option im Tablet. Wer zuletzt schaltet, gewinnt.
- Drehknöpfe mit Stellungen (MFD, Range, Bearing) gelten ab der ersten Bewegung oder ab dem Start des Profils.

## Testliste

Am Boden mit Strom:

- [ ] Jede Taste und jeder Knopf löst die Funktion aus der Tabelle aus
- [ ] HDG, CRS, ALT und Baro stimmen mit den Displays überein
- [ ] Im Kursbetrieb wechselt nur das Label HDG auf TRK, das V/S-Fenster bleibt
- [ ] Bearing 1 und 2 zeigen VOR, OFF und ADF richtig an, links und rechts
- [ ] ND-Knopf: alle fünf Stellungen, links und rechts; NAV zeigt 360°, auch direkt aus VOR oder PLAN
- [ ] Ohne Strom sind die Displays dunkel
- [ ] MCDU: jede Taste löst die FMS-Funktion aus der Tabelle aus, Pfeil hoch / runter blättert die Infoseite

Im Flug:

- [ ] IAS, VS, ALT SEL, NAV und APPR: LEDs, Punkte und Striche stimmen
- [ ] SPD + macht schneller, V/S + steigt

## Anpassen

Die `.mfproj`-Dateien werden erzeugt. Änderungen gehören in `tools/build_profiles.py`:

```powershell
python tools/build_profiles.py
```

Mit `--source <Ordner>` prüft das Skript zusätzlich, ob alle Variablen in einem Checkout des DH8D-Repos vorkommen. Das lohnt sich nach jedem Update des Flugzeugs.

`simwatcher-dh8d.yaml` ist die passende Variablenliste für SimWatcher.

Die Prüfung der Tastennummern braucht die Joystick-Definitionen von MobiFlight. Liegt es nicht im Standardordner, setze vorher `MOBIFLIGHT_DIR`.

## Lizenz

[GPL-3.0](LICENSE). Dieses Projekt gehört nicht zu tcplanes, MobiFlight oder WinCtrl. Nur für den Flugsimulator.
