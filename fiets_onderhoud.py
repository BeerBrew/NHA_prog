"""Onderhoudsplanner voor een elektrische fiets. Python 3, geen extra pakketten."""
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

DB = Path(__file__).with_name("fiets_onderhoud.db")


def verbinding():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def start_database():
    with verbinding() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS standen (
            id INTEGER PRIMARY KEY, datum TEXT NOT NULL UNIQUE,
            km INTEGER NOT NULL CHECK(km >= 0));
        CREATE TABLE IF NOT EXISTS planning (
            id INTEGER PRIMARY KEY, week_start TEXT NOT NULL UNIQUE,
            km INTEGER NOT NULL CHECK(km >= 0));
        CREATE TABLE IF NOT EXISTS onderhoud (
            id INTEGER PRIMARY KEY, onderdeel TEXT NOT NULL UNIQUE,
            interval_km INTEGER NOT NULL CHECK(interval_km > 0),
            laatst_bij_km INTEGER NOT NULL CHECK(laatst_bij_km >= 0));
        """)


def vraag_getal(tekst, minimum=0):
    while True:
        try:
            n = int(input(tekst).strip())
            if n >= minimum:
                return n
        except ValueError:
            pass
        print(f"Voer een geheel getal in vanaf {minimum}.")


def vraag_datum(tekst, standaard=None):
    while True:
        invoer = input(tekst).strip()
        if not invoer and standaard is not None:
            return standaard
        try:
            return date.fromisoformat(invoer)
        except ValueError:
            print("Gebruik JJJJ-MM-DD, bijvoorbeeld 2027-01-04.")


def huidige_stand(con):
    rij = con.execute("SELECT km, datum FROM standen ORDER BY datum DESC LIMIT 1").fetchone()
    return rij


def registreer_stand():
    dag = vraag_datum("Datum (JJJJ-MM-DD, Enter = vandaag): ", date.today())
    km = vraag_getal("Kilometerstand: ")
    with verbinding() as con:
        eerdere = con.execute("SELECT datum, km FROM standen WHERE datum < ? ORDER BY datum DESC LIMIT 1", (dag.isoformat(),)).fetchone()
        latere = con.execute("SELECT datum, km FROM standen WHERE datum > ? ORDER BY datum ASC LIMIT 1", (dag.isoformat(),)).fetchone()
        if (eerdere and km < eerdere['km']) or (latere and km > latere['km']):
            print("Niet opgeslagen: kilometerstand past niet bij de chronologie.")
            return
        con.execute("INSERT INTO standen(datum, km) VALUES (?, ?) ON CONFLICT(datum) DO UPDATE SET km=excluded.km", (dag.isoformat(), km))
    print("Kilometerstand opgeslagen.")


def plan_week():
    dag = vraag_datum("Datum in de geplande week (JJJJ-MM-DD): ")
    maandag = dag - timedelta(days=dag.weekday())
    if maandag + timedelta(days=6) < date.today():
        print("Kies een huidige of toekomstige week.")
        return
    km = vraag_getal("Verwachte kilometers die week: ")
    with verbinding() as con:
        con.execute("INSERT INTO planning(week_start, km) VALUES (?, ?) ON CONFLICT(week_start) DO UPDATE SET km=excluded.km", (maandag.isoformat(), km))
    print(f"Planning opgeslagen voor week vanaf {maandag}.")


def onderhoud_instellen():
    naam = input("Onderdeel (bijvoorbeeld ketting, remmen, service): ").strip()
    if not naam:
        print("Onderdeel mag niet leeg zijn.")
        return
    interval = vraag_getal("Onderhoud iedere hoeveel km? ", 1)
    laatste = vraag_getal("Kilometerstand bij laatste onderhoud / startpunt: ")
    with verbinding() as con:
        con.execute("INSERT INTO onderhoud(onderdeel, interval_km, laatst_bij_km) VALUES (?, ?, ?) ON CONFLICT(onderdeel) DO UPDATE SET interval_km=excluded.interval_km, laatst_bij_km=excluded.laatst_bij_km", (naam, interval, laatste))
    print("Onderhoudsregel opgeslagen.")


def onderhoud_uitgevoerd():
    naam = input("Welk onderdeel is onderhouden? ").strip()
    km = vraag_getal("Kilometerstand tijdens onderhoud: ")
    with verbinding() as con:
        cur = con.execute("UPDATE onderhoud SET laatst_bij_km=? WHERE onderdeel=? COLLATE NOCASE", (km, naam))
        if not cur.rowcount:
            print("Onderdeel niet gevonden. Stel eerst een onderhoudsregel in.")
            return
    print("Onderhoud geregistreerd; volgende grens is opnieuw berekend.")


def overzicht():
    with verbinding() as con:
        stand = huidige_stand(con)
        if stand is None:
            print("\nVoer eerst je huidige kilometerstand in (keuze 1).")
            return
        vandaag = date.today()
        km = stand['km']
        print(f"\n--- FIETSOVERZICHT ---\nLaatste stand: {km} km op {stand['datum']}")
        regels = con.execute("SELECT * FROM onderhoud ORDER BY onderdeel").fetchall()
        if not regels:
            print("Nog geen onderhoudsregels ingesteld (keuze 3).")
        else:
            print("\nONDERHOUD:")
            for r in regels:
                grens = r['laatst_bij_km'] + r['interval_km']
                rest = grens - km
                status = "ONDERHOUD NODIG" if rest <= 0 else ("BINNENKORT" if rest <= 100 else "OK")
                print(f"- {r['onderdeel']}: bij {grens} km; nog {max(rest, 0)} km [{status}]")
        plannen = con.execute("SELECT week_start, km FROM planning ORDER BY week_start").fetchall()
        print("\nGEPLANDE WEKEN (vanaf laatste geregistreerde stand):")
        totaal = km
        iets = False
        for r in plannen:
            week = date.fromisoformat(r['week_start'])
            if week + timedelta(days=6) < max(vandaag, date.fromisoformat(stand['datum'])):
                continue
            iets = True
            totaal += r['km']
            print(f"- Week {week}: +{r['km']} km => verwacht {totaal} km")
            for item in regels:
                grens = item['laatst_bij_km'] + item['interval_km']
                if totaal >= grens and totaal - r['km'] < grens:
                    print(f"  ! Geplande onderhoudsgrens voor {item['onderdeel']} wordt bereikt.")
        if not iets:
            print("Geen toekomstige weken gepland (keuze 2).")
        print("Let op: dit is een prognose; geplande ritten worden niet als werkelijk gereden geboekt.")


def geschiedenis():
    with verbinding() as con:
        rijen = con.execute("SELECT datum, km FROM standen ORDER BY datum").fetchall()
    print("\n--- KILOMETERGESCHIEDENIS ---")
    vorige = None
    for r in rijen:
        verschil = "eerste registratie" if vorige is None else f"+{r['km'] - vorige} km"
        print(f"{r['datum']}: {r['km']} km ({verschil})")
        vorige = r['km']
    if not rijen:
        print("Nog geen registraties.")


def main():
    start_database()
    while True:
        print("\n=== INTAKE E-BIKE ONDERHOUDSPLANNER ===")
        print("1. Kilometerstand registreren")
        print("2. Toekomstige week plannen of wijzigen")
        print("3. Onderhoudsinterval instellen of wijzigen")
        print("4. Onderhoud uitgevoerd registreren")
        print("5. Overzicht en waarschuwingen")
        print("6. Kilometerhistorie")
        print("0. Afsluiten")
        keuze = input("Je keuze: ").strip()
        acties = {'1': registreer_stand, '2': plan_week, '3': onderhoud_instellen,
                  '4': onderhoud_uitgevoerd, '5': overzicht, '6': geschiedenis}
        if keuze == '0':
            print("Tot ziens!")
            break
        if keuze in acties:
            acties[keuze]()
        else:
            print("Ongeldige keuze.")


if __name__ == '__main__':
    main()
