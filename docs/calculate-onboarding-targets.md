# `/calculate-onboarding-targets`

Frontend-Integrationsdokumentation für den Onboarding-Kalkulator.

## 1. Zweck

Der Endpoint berechnet Startwerte für ein Ernährungs- und Fitness-Onboarding. Er liefert:

- täglichen Grundumsatz und Gesamtumsatz
- empfohlene Kalorienzufuhr für das Ziel
- Makros in Gramm
- tägliches Wasserziel
- Konfidenz der Schätzung
- erklärende Hinweise/Warnungen für die UI

Dieser Endpoint ist ideal für:

- eine Abschluss-/Review-Seite im Onboarding
- eine Live-Vorschau während der Formularausfüllung
- nachträgliche Aktualisierung von Zielwerten, wenn Nutzer optionale Felder ergänzt

---

## 2. Technische Eckdaten

- **Methode:** `POST`
- **Pfad:** `/calculate-onboarding-targets`
- **Content-Type:** `application/json`
- **Antwortformat:** `application/json`
- **Auth:** keine explizite Auth-Dependency im Route-Code


## 4. Request-Body

### 4.1 Vollständiges Schema

```json
{
  "sex": "male | female | other",
  "date_of_birth": "YYYY-MM-DD",
  "height_cm": 180,
  "weight_kg": 80,
  "body_fat_pct": 22,
  "goal": "lose | maintain | gain",
  "weekly_goal_kg": 0.5,
  "activity_level": "sedentary | lightly_active | moderately_active | very_active | extra_active",
  "sport": "running | cycling | swimming | strength | team | mixed",
  "training_level": "recreational | amateur | competitive | elite",
  "training_days_per_week": 4,
  "sweat_level": "low | moderate | heavy | very_heavy",
  "resting_hr": 60,
  "vo2max": 50
}
```

### 4.2 Pflichtfelder

| Feld | Typ | Validierung | Bedeutung |
|---|---|---|---|
| `sex` | string | `male`, `female`, `other` | Biologisches/semantisches Geschlecht für die Berechnung |
| `date_of_birth` | date | Alter aus Datum muss zwischen 15 und 80 Jahren liegen | Wird zur Altersberechnung verwendet |
| `height_cm` | number | `> 0` | Körpergröße in Zentimetern |
| `weight_kg` | number | `> 0` | Körpergewicht in Kilogramm |
| `goal` | string | `lose`, `maintain`, `gain` | Zielrichtung des Nutzers |
| `weekly_goal_kg` | number | `> 0` | Wochenziel in kg; serverseitig auch bei `maintain` erforderlich |
| `activity_level` | string | eine der 5 Stufen | Grundaktivitätsniveau |
| `sweat_level` | string | `low`, `moderate`, `heavy`, `very_heavy` | Schweiß-/Hydrationsfaktor |

### 4.3 Optionale Felder

| Feld | Typ | Validierung | Bedeutung | Frontend-Hinweis |
|---|---|---|---|---|
| `body_fat_pct` | number \| null | aktuell keine harte Server-Grenze | Führt zu einer anderen BMR-Formel | Sehr nützlich für athletische Nutzer |
| `sport` | string \| null | bei Wert muss ein bekanntes Literal verwendet werden | Sportart für Aktivitätsmodell | Nur anzeigen, wenn Nutzer trainiert |
| `training_level` | string \| null | bei Wert muss ein bekanntes Literal verwendet werden | Leistungsniveau | Sollte zusammen mit `sport` erfasst werden |
| `training_days_per_week` | integer \| null | `1–7` | Wie oft pro Woche trainiert wird | Optionales Feld mit Zahleneingabe/Stepper |
| `resting_hr` | integer \| null | derzeit keine harte Server-Grenze | Ruhepuls | Kann später für präzisere Schätzungen genutzt werden |
| `vo2max` | number \| null | derzeit keine harte Server-Grenze | VO₂max-Wert | Vor allem für Ausdauerathleten sinnvoll |

---

## 5. Validierungsregeln und wichtige Frontend-Implikationen

### 5.1 Harte Server-Validierung

Der Server liefert `422 Unprocessable Entity`, wenn z. B.:

- Pflichtfelder fehlen
- Enum-Werte ungültig sind
- `height_cm` oder `weight_kg` `<= 0` sind
- `weekly_goal_kg` `<= 0` ist
- `training_days_per_week` außerhalb von `1–7` liegt
- das Alter aus `date_of_birth` unter 15 oder über 80 liegt

### 5.2 Wichtige Besonderheit für das Frontend

`weekly_goal_kg` ist **serverseitig Pflicht** und muss `> 0` sein — **auch bei `goal = "maintain"`**.

Das bedeutet für das Frontend:

- entweder ein kleiner Standardwert wie `0.1` senden
- oder das Feld beim Maintain-Flow trotzdem pflichtig machen

### 5.3 Weiche Plausibilitätschecks

Der Server begrenzt aktuell nicht streng:

- `body_fat_pct`
- `resting_hr`
- `vo2max`

Für eine gute UX sollte das Frontend trotzdem sinnvolle Plausibilitätsgrenzen prüfen, z. B.:

- `body_fat_pct`: 0–60
- `resting_hr`: 30–120
- `vo2max`: realistische Sportlerbereiche

So lassen sich unrealistische Eingaben früh abfangen, auch wenn der Server sie akzeptiert.

---

## 6. Response-Body

### 6.1 Schema

```json
{
  "bmr": 1680.45,
  "bmr_formula": "mifflin-st-jeor",
  "neat": 420.11,
  "tef": 168.05,
  "daily_activity_kcal": 260.0,
  "tdee": 2528.61,
  "intake_target": 2100.0,
  "goal": "lose",
  "weekly_goal_kg": 0.5,
  "deficit_kcal": 550.0,
  "surplus_kcal": null,
  "macros": {
    "protein_g": 183.75,
    "fat_g": 70.0,
    "carb_g": 183.75
  },
  "daily_water_goal_ml": 3150,
  "confidence": "medium",
  "notes": [
    "No body fat % provided — BMR may be less accurate for athletes.",
    "No VO₂max provided — activity expenditure uses population averages.",
    "These targets are a starting estimate. They will improve after 14 days of logging."
  ]
}
```

### 6.2 Feldbeschreibung

| Feld | Typ | Bedeutung |
|---|---|---|
| `bmr` | number | berechneter Grundumsatz |
| `bmr_formula` | string | `katch-mccardle` oder `mifflin-st-jeor` |
| `neat` | number | Alltagsverbrauch / Non-Exercise Activity Thermogenesis |
| `tef` | number | Thermic Effect of Food, hier 10 % vom BMR |
| `daily_activity_kcal` | number | Aktivitäts-/Trainingsexpenditure pro Tag |
| `tdee` | number | Gesamtumsatz (`BMR + NEAT + TEF + daily_activity_kcal`) |
| `intake_target` | number | empfohlene Kalorienzufuhr |
| `goal` | string | Echo des Ziels |
| `weekly_goal_kg` | number | Echo des Wochenziels |
| `deficit_kcal` | number \| null | nur bei `lose` gesetzt |
| `surplus_kcal` | number \| null | nur bei `gain` gesetzt |
| `macros` | object | Makronährstoffe in Gramm |
| `daily_water_goal_ml` | integer | Tageswasserziel in Millilitern |
| `confidence` | string | `high`, `medium`, `low` |
| `notes` | string[] | erklärende Hinweise/Warnungen |

---

## 7. Berechnungslogik auf hoher Ebene

### 7.1 BMR

Der Grundumsatz wird über `compute_bmr(...)` berechnet.

Verhalten:

- **mit `body_fat_pct`** → Katch-McArdle
- **ohne `body_fat_pct`** → Mifflin-St Jeor
- **mit `sex = "other"` und ohne `body_fat_pct`** → Mittelwert aus männlicher und weiblicher Mifflin-St-Jeor-Berechnung

### 7.2 NEAT

NEAT basiert auf `activity_level`:

| Activity Level | Multiplikator |
|---|---:|
| `sedentary` | 0.15 |
| `lightly_active` | 0.20 |
| `moderately_active` | 0.25 |
| `very_active` | 0.35 |
| `extra_active` | 0.45 |

Zusätzlich kann ein Sportfaktor berücksichtigt werden.

### 7.3 TEF

TEF wird als `10 %` von BMR berechnet.

### 7.4 Aktivitätskalorien

Wenn `training_days_per_week` gesetzt ist, berechnet der Endpoint Aktivitätskalorien aus:

- Sportart
- Trainingslevel
- Trainingstagen pro Woche
- optional `vo2max`

Wenn `training_days_per_week` fehlt, ist `daily_activity_kcal = 0.0`.

### 7.5 TDEE

```text
TDEE = BMR + NEAT + TEF + daily_activity_kcal
```

### 7.6 Intake-Ziel

- `lose`: tägliches Defizit aus `weekly_goal_kg` (`weekly_goal_kg * 7700 / 7`)
- `gain`: täglicher Überschuss aus `weekly_goal_kg`
- `maintain`: `intake_target = tdee`

Wichtig:

- Bei `lose` wird `intake_target` nie unter den BMR gedrückt
- Falls ein zu großes Defizit angefragt wird, setzt der Endpoint einen BMR-Floor und ergänzt eine Warnung in `notes`

### 7.7 Makros

Makroverteilung je nach Ziel:

| Goal | Protein | Fett | Carbs |
|---|---:|---:|---:|
| `lose` | 35 % | 30 % | 35 % |
| `maintain` | 30 % | 30 % | 40 % |
| `gain` | 30 % | 25 % | 45 % |

### 7.8 Wasserziel

Das Wasserziel wird aus Körpergewicht, Training und Schweißlevel abgeleitet.

Frontends sollten das Feld als **Tagesziel in Millilitern** darstellen, z. B. `3.1 L` statt nur `3150 ml`.

### 7.9 Confidence

| Zustand | Confidence |
|---|---|
| alle optionalen Felder vorhanden (`body_fat_pct`, `resting_hr`, `vo2max`) | `high` |
| mindestens ein optionales Feld vorhanden | `medium` |
| keine optionalen Felder vorhanden | `low` |

---

## 8. `notes`-Feld

`notes` ist für das Frontend besonders wichtig, weil hier Datenlücken oder Modellannahmen erklärt werden.

Typische Hinweise:

- `No body fat % provided — BMR may be less accurate for athletes.`
- `No VO₂max provided — activity expenditure uses population averages.`
- `No resting heart rate — Karvonen HR correction unavailable until set.`
- `Training days not set — activity expenditure excluded from TDEE.`
- `No sport set — mixed sport averages used for activity estimate.`
- `No training level set — recreational defaults applied.`
- `Requested deficit exceeds safe limit — intake target set to BMR floor.`
- `These targets are a starting estimate. They will improve after 14 days of logging.`

### UI-Empfehlung

- Hinweise als Info-/Warnkarten darstellen
- Warnungen zur Datenqualität oberhalb der Ergebnisliste anzeigen
- `notes` nicht verstecken; sie helfen beim Vertrauensaufbau

---

## 9. Frontend-Workflow-Empfehlung

### 9.1 Empfohlener Flow

1. Nutzer füllt Onboarding-Formular aus
2. Frontend prüft Pflichtfelder lokal
3. Beim Validieren oder beim finalen Submit wird der Endpoint aufgerufen
4. Ergebnisdaten werden in einem Summary-Screen angezeigt
5. Nutzer kann danach die Zielwerte speichern oder direkt übernehmen

### 9.2 Empfohlene UI-Zustände

- `idle` – Formular noch nicht gestartet
- `editing` – Daten werden bearbeitet
- `validating` – clientseitige Prüfung läuft
- `loading` – Request an den Server läuft
- `success` – Zielwerte wurden berechnet
- `warning` – Berechnung erfolgreich, aber mit niedriger/medium confidence oder mehreren Hinweisen
- `error` – 422 oder Netzwerkfehler

### 9.3 Gute UX-Praktiken

- `weekly_goal_kg` bei `maintain` nicht verstecken, sondern als Pflichtfeld mit kleinem Standardwert behandeln
- optional Felder nach und nach sichtbar machen
- `notes` immer anzeigen, auch wenn die Berechnung erfolgreich war
- `confidence` visuell markieren, z. B. mit Ampel oder Badge
- Wasserziel und Kalorienwerte in gut lesbaren Einheiten darstellen

---

## 10. Beispiel-Request

```json
{
  "sex": "female",
  "date_of_birth": "1996-05-12",
  "height_cm": 168,
  "weight_kg": 62,
  "goal": "lose",
  "weekly_goal_kg": 0.4,
  "activity_level": "moderately_active",
  "sport": "running",
  "training_level": "amateur",
  "training_days_per_week": 4,
  "sweat_level": "moderate",
  "body_fat_pct": 24,
  "resting_hr": 58,
  "vo2max": 47
}
```

### Hinweis zum Beispiel

Das Beispiel ist ideal für eine athletische Nutzerin mit zusätzlichen Leistungsdaten. Dadurch steigt die Konfidenz und der Endpoint kann eine genauere BMR-Formel verwenden.

---

## 11. Beispiel-Response

```json
{
  "bmr": 1438.2,
  "bmr_formula": "katch-mccardle",
  "neat": 359.55,
  "tef": 143.82,
  "daily_activity_kcal": 224.0,
  "tdee": 2165.57,
  "intake_target": 1722.7,
  "goal": "lose",
  "weekly_goal_kg": 0.4,
  "deficit_kcal": 440.0,
  "surplus_kcal": null,
  "macros": {
    "protein_g": 150.49,
    "fat_g": 57.42,
    "carb_g": 150.49
  },
  "daily_water_goal_ml": 2390,
  "confidence": "high",
  "notes": [
    "These targets are a starting estimate. They will improve after 14 days of logging."
  ]
}
```

> Die Zahlen sind illustrativ und können je nach Eingaben und Tagesdatum leicht abweichen.

---

## 12. `fetch`-Beispiel für das Frontend

```ts
async function calculateOnboardingTargets(payload: any) {
  const response = await fetch('/calculate-onboarding-targets', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorBody = await response.json();
    throw errorBody;
  }

  return response.json();
}
```

### Fehlerbehandlung im Frontend

Bei `422` liefert FastAPI eine `detail`-Liste. Diese sollte im Frontend entweder:

- feldgenau in Formularfehler übersetzt werden
- oder in einer zentralen Fehlermeldung zusammengefasst werden

Beispiel eines Validation-Errors:

```json
{
  "detail": [
    {
      "type": "greater_than",
      "loc": ["body", "height_cm"],
      "msg": "Input should be greater than 0",
      "input": 0,
      "ctx": { "gt": 0.0 }
    }
  ]
}
```

### Mapping-Empfehlung

- `loc[1]` auf den Feldnamen mappen
- `msg` direkt unter dem Feld anzeigen
- bei mehreren Fehlern die ersten 1–3 prominent anzeigen

---

## 13. Frontend-Integrationshinweise nach Feldgruppe

### Basisdaten

- `sex`
- `date_of_birth`
- `height_cm`
- `weight_kg`
- `goal`
- `weekly_goal_kg`
- `activity_level`
- `sweat_level`

Diese Felder sollten im UI immer sichtbar sein.

### Leistungsdaten

- `body_fat_pct`
- `resting_hr`
- `vo2max`
- `sport`
- `training_level`
- `training_days_per_week`

Diese Felder können als „optional für genauere Schätzung“ gruppiert werden.

### Ergebnisdaten

- `bmr`
- `tdee`
- `intake_target`
- `macros`
- `daily_water_goal_ml`
- `confidence`
- `notes`

Diese Daten eignen sich für eine Ergebnis-Karte oder ein Summary-Dashboard.

---

## 14. Praktische Hinweise für Produkt/UX

1. **Konfidenz sichtbar machen**
   - `high`, `medium`, `low` als Badge oder Ampel anzeigen

2. **Notizen nicht ignorieren**
   - Sie erklären, warum die Schätzung noch grob ist

3. **Maintain-Flow beachten**
   - `weekly_goal_kg` trotzdem senden

4. **Einheiten klar darstellen**
   - cm, kg, ml, kcal, g

5. **Optionalfelder sinnvoll staffeln**
   - erst Basics, dann sportliche Zusatzdaten

6. **Ergebnisse speichern**
   - idealerweise direkt in Profil-/Ziel-Modelle überführen

---

## 15. Zusammenfassung

`POST /calculate-onboarding-targets` ist der zentrale Endpoint für die Berechnung von Startwerten im Onboarding. Für eine gute Frontend-Integration solltest du:

- die Pflichtfelder streng lokal validieren
- `weekly_goal_kg` auch bei `maintain` mitschicken
- optionale Felder als Genauigkeits-Booster behandeln
- `notes` und `confidence` sichtbar im UI darstellen
- 422-Fehler feldgenau abbilden

Wenn du möchtest, kann ich dir als Nächstes auch noch:

- eine passende **Frontend-Formularstruktur**
- ein **TypeScript-Interface** für Request/Response
- oder ein kleines **React/Vue-Beispiel** zur Integration

erstellen.
