# Kindle-Dashboard (Kalender + Wetter)

Ein alter Kindle Paperwhite 4 (1072 × 1448) zeigt Termine aus dem Google Kalender und das Wetter für Alfter.

- **`generator/render.py`** erzeugt ein Graustufen-PNG. Die Daten kommen von Open-Meteo (Wetter) und aus einer ICS-Adresse (Kalender).
- **`.github/workflows/render.yml`** rendert das Bild alle 30 Minuten auf GitHub Actions und veröffentlicht es über GitHub Pages.
- **`kindle/`** enthält die Dateien für den gejailbreakten Kindle. Das Scriptlet „Dashboard starten“ lädt das Bild, zeigt es an und schickt den Kindle bis zur nächsten Aktualisierung in den Schlaf. Nachts (23–6 Uhr) wird nicht aktualisiert.

## 1. GitHub einrichten

1. Ein neues Repository `kindle-dashboard` anlegen und diesen Ordner hochladen. Für GitHub Pages im Free-Plan muss es **öffentlich** sein.
2. Den **Google-Kalender-Link** holen: Google Kalender öffnen → Einstellungen → Kalender auswählen → „Privatadresse im iCal-Format“.
3. Unter Repository → Settings → Secrets and variables → Actions zwei Secrets anlegen:
   - `ICS_URLS`: die iCal-Adresse(n), mehrere durch Leerzeichen getrennt.
   - `IMAGE_NAME`: ein langer Zufallsname, z. B. von einem Passwortgenerator, **nur Buchstaben und Ziffern**. So ist die Bild-URL nicht erratbar.
4. Unter Settings → Pages bei „Source“ die Option **GitHub Actions** wählen.
5. Unter Actions → „Render Kindle dashboard“ → **Run workflow** einmal von Hand starten.
6. Das Bild liegt danach unter `https://<github-name>.github.io/kindle-dashboard/<IMAGE_NAME>.png`.

> GitHub pausiert geplante Workflows in öffentlichen Repos nach 60 Tagen ohne Commit. Dann den Workflow unter Actions wieder aktivieren oder ab und zu etwas committen.

## 2. Lokale Vorschau

```powershell
python -m pip install -r generator/requirements.txt
python generator/render.py --demo --out preview.png
```

Mit `ICS_URLS` als Umgebungsvariable und ohne `--demo` werden die echten Termine verwendet.

## 3. Kindle

1. Den Kindle jailbreaken: Der Jailbreak-Assistent von kindlemodding.org empfiehlt für PW4 mit Firmware 5.18.1 **SpiderCat**, als Alternativen Sanctuary oder SpringBreak. KUAL wird nicht mehr gebraucht, Programme starten als Scriptlets (`.sh`-Dateien in `documents`).
2. Die Ordner `kindle/dashboard` und `kindle/documents` per USB ins Hauptverzeichnis des Kindle kopieren. Der Inhalt von `documents` wird dabei mit dem vorhandenen Ordner zusammengeführt.
3. Zum Ausprobieren in der Bibliothek **„Dashboard Test“** antippen. Es zeigt 20 Sekunden lang ein Testbild an und schreibt Systeminfos nach `dashboard/test-info.txt`.
4. In `dashboard/url.txt` die Bild-URL aus Schritt 1.6 eintragen.
5. In der Bibliothek **„Dashboard starten“** antippen.

**Beenden:** Den Ein/Aus-Schalter etwa 40 Sekunden gedrückt halten. Der Kindle startet dann neu und zeigt wieder die normale Oberfläche.
Das Protokoll liegt in `dashboard/log.txt`.
