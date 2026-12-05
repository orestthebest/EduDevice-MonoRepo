# EduDevice REST-API V2.14 – Anleitung für die WebApp

Basis-URL am Server (nur intern): `http://127.0.0.1:8000`  ·  Swagger: `http://172.20.1.115:8000/docs`
Alle Endpunkte außer Login/Register/Passwort-Reset brauchen den Header `Authorization: Bearer <token>`.
Rollen wie in der DB: `schueler`, `lehrkraft`, `admin`.

## Welche Funktion wird durch welchen Endpunkt ersetzt

| Orest (alt, direktes SQL) | Neu (REST-API) | Wer |
|---|---|---|
| `login/+page.server.js` SELECT users + `createSession` | `POST /auth/login` (Form: username, password) → `access_token`, `role`, ... | alle |
| Rolle im Login-Formular prüfen | Antwort-Feld `role` mit gewählter Rolle vergleichen | – |
| `register/+page.server.js` INSERT users | `POST /auth/register` JSON `{first_name,last_name,username,email,password,role}` role = `schueler`/`lehrkraft` | alle |
| `validateSession` (hooks.server.js) | `GET /auth/me` mit Token aus Cookie | alle |
| `invalidateSession` (Logout) | nur Cookie löschen (JWT ist zustandslos) | – |
| `getClasses` | `GET /classes` | lehrkraft, admin |
| `getClass` | `GET /classes/{id}` | admin |
| `getClassStudents` | `GET /classes/{id}/students` | admin |
| `getAssignableStudents` | `GET /classes/{id}/assignable-students` | admin |
| `addStudentToClass` | `POST /classes/{id}/students` JSON `{student_id}` | admin |
| `removeStudentFromClass` | `DELETE /classes/{id}/students/{student_id}` | admin |
| `getSubjectsForUser` | `GET /subjects` | alle (gefiltert nach Rolle) |
| `getSubjectNames` | `GET /subjects/names` | lehrkraft, admin |
| `createClassSubject` | `POST /subjects` JSON `{class_id, name}` | lehrkraft |
| `getClassSubjectForUser` | `GET /subjects/{id}` (404 wenn kein Zugriff) | alle |
| `deleteClassSubject` | `DELETE /subjects/{id}` (409 wenn Noten/Quiz/Hausübung/Stundenplan dranhängen) | lehrkraft des Fachs |
| `getSubjectStudents` | `GET /subjects/{id}/students` | lehrkraft des Fachs |
| `getAddableStudents` | `GET /subjects/{id}/addable-students` | lehrkraft des Fachs |
| `addStudent` | `POST /subjects/{id}/students` JSON `{student_id}` | lehrkraft des Fachs |
| `removeStudent` | `DELETE /subjects/{id}/students/{student_id}` | lehrkraft des Fachs |
| `getMaterials` | `GET /subjects/{id}/materials` | alle mit Zugriff |
| `saveFile` + `insertMaterial` | `POST /subjects/{id}/materials` multipart: `title`, `file` | lehrkraft des Fachs |
| `deleteMaterial` + `deleteFile` | `DELETE /subjects/{id}/materials/{material_id}` | lehrkraft des Fachs |
| `ALLOWED_EXTENSIONS`, `MAX_SIZE` (files.js) | `GET /materials/config` → `{allowed_extensions, max_size_mb}` | alle |
| `getRecentMaterials` | `GET /materials/recent?limit=6` | alle |
| `materials/[id]/+server.js` | `GET /materials/{id}/download` (Datei durchreichen) | alle mit Zugriff |

Die Feldnamen in den Antworten sind dieselben wie in Orests SQL (`subject_name`, `class_name`,
`teacher_name`, `file_count`, `student_count`, `original_name`, `size_bytes`, `uploaded_at`, `ext` ...),
damit die `.svelte`-Seiten fast nicht geändert werden müssen.

## Wichtig: echte IP mitschicken
Bei Login und Register immer `clientIp: event.getClientAddress()` mitgeben. Sonst kommen alle Anfragen von 127.0.0.1
und das Rate-Limit (Login 10/min, Register 5/min) gilt für **alle Benutzer zusammen**.

## Fehlercodes
`400` falsche Eingabe · `401` nicht eingeloggt / Token abgelaufen → zu `/login` · `403` keine Berechtigung ·
`404` nicht gefunden oder kein Zugriff · `409` Duplikat / blockiert · `413` Datei > 50 MB · `422` Feld fehlt/falsch · `429` zu viele Versuche

## Was im Frontend weg kann
`database.js`, `auth.js`, `classes.js`, `subjects.js`, `files.js` → ersetzt durch `api.js`
(Vorlage: `backend/docs/api_beispiel.js` → nach `frontend/src/lib/server/api.js` kopieren).
`mysql2` und `bcrypt` aus `package.json`, DB-Zugangsdaten aus `frontend/.env`.
Neu in `.env`: `API_URL=http://127.0.0.1:8000`.
Danach: MySQL-User `orest` wird gelöscht.

## Beispiel: Login-Action
```js
import { login } from '$lib/server/api.js';
const result = await login(username, password, getClientAddress()); // action bekommt { request, cookies, url, getClientAddress }
if (!result) return fail(400, { username, error: 'Wrong username or password' });
if (result.role !== role) return fail(400, { username, error: 'This account does not have the selected role' });
cookies.set('token', result.access_token, { path: '/', httpOnly: true, sameSite: 'lax',
  secure: url.protocol === 'https:', maxAge: 60 * 60 });
```

## Beispiel: hooks.server.js
```js
import { api } from '$lib/server/api.js';
export async function handle({ event, resolve }) {
  const token = event.cookies.get('token');
  event.locals.token = token ?? null;
  event.locals.user = null;
  if (token) {
    const res = await api('/auth/me', { token });
    if (res.ok) event.locals.user = await res.json();
    else event.cookies.delete('token', { path: '/' });
  }
  return resolve(event);
}
```

## Beispiel: Upload weiterreichen
```js
const form = await request.formData();           // enthält title + file
const res = await api(`/subjects/${params.id}/materials`, { method: 'POST', token: locals.token, form });
if (!res.ok) return fail(res.status, { error: (await res.json()).detail });
```

## Benutzerprofil (V2.5, Schema V4.5)

Die User-ID kommt immer aus dem JWT, nie aus dem Request. `GET /auth/me` liefert jetzt zusätzlich
`profile_image` (Dateiname oder `null`).

| Methode + Pfad | Body | Antwort |
|---|---|---|
| `PATCH /users/me` | JSON `{ "email": "..." }` | `200` UserOut · `409` E-Mail vergeben · `422` ungültig |
| `POST /users/me/avatar` | multipart, Feld `file` (jpg/png/webp, max. 2 MB) | `200 { "profile_image": "8-1761680000000.webp" }` · `413` zu groß · `400` falscher Typ / kaputtes Bild |
| `DELETE /users/me/avatar` | – | `204` (auch wenn kein Bild da war) |
| `GET /users/avatar/{filename}` | – | Bild (`image/webp`), nur mit Token · `404` |

- Bei `PATCH /users/me` werden andere Felder (`role`, `username` …) ignoriert, nur die E-Mail wird geändert.
  Die E-Mail wird kleingeschrieben gespeichert; Leerzeichen am Rand → `422` (wie bei Register), also im Frontend `trim()`.
- Der Typ wird am echten Bildinhalt geprüft, nicht an der Endung. Das Bild wird mittig quadratisch
  auf 256×256 zugeschnitten und als WebP gespeichert; das alte Bild wird gelöscht.
- Jeder Upload bekommt einen neuen Dateinamen → kein Browser-Cache-Problem nach einem neuen Bild.
- `GET /users/avatar/...` braucht den Bearer-Token. Ein `<img src>` direkt auf die API schickt keinen
  Token mit → das Bild über eine SvelteKit-Route weiterreichen:

```js
// src/routes/avatar/[file]/+server.js
import { api } from '$lib/server/api.js';
import { error } from '@sveltejs/kit';
export async function GET({ params, locals }) {
  if (!locals.token) error(401, 'Nicht eingeloggt');
  const res = await api(`/users/avatar/${encodeURIComponent(params.file)}`, { token: locals.token });
  if (!res.ok) error(res.status, 'Bild nicht gefunden');
  return new Response(res.body, { headers: { 'Content-Type': 'image/webp', 'Cache-Control': 'private, max-age=86400' } });
}
```

## Entschuldigungssystem (V2.6, Schema V4.6)

Fehlstunde = `attendance`-Zeile mit `status` `abwesend` oder `verspaetet`. Die Verbindung zur Entschuldigung
steht in `attendance.excuse_id` (keine Extra-Tabelle). **Unentschuldigt** = keine Entschuldigung oder abgelehnt;
abgelehnte Stunden können neu eingereicht werden. Stunden mit `lessons.cancelled = true` zählen nicht.
Klassenvorstand = `classes.class_teacher_id`, Klasse der SchülerIn über `student_classes`.

| Methode + Pfad | Rolle | Body / Query | Antwort |
|---|---|---|---|
| `GET /attendance/me?unexcused=true` | schueler | ohne `unexcused` → alle eigenen Fehlstunden | `[AbsenceOut]`, neueste zuerst |
| `POST /excuses` | schueler | `{ "reason": "...", "attendance_ids": [4, 5] }` | `201 ExcuseOut` · `400` fremde / schon entschuldigte Stunde |
| `GET /excuses/me` | schueler | – | `[ExcuseOut]`, neueste zuerst |
| `GET /excuses/class-teacher?status=pending` | lehrkraft (Klassenvorstand), admin (alle) | `status` optional | `[ExcuseOut]` mit `class_name` |
| `PATCH /excuses/{id}` | Klassenvorstand der SchülerIn, admin | `{ "status": "accepted" \| "rejected", "teacher_comment": "..." }` | `200 ExcuseOut` · `404` nicht mein Schüler · `409` schon bearbeitet |

```json
// AbsenceOut
{ "attendance_id": 4, "date": "2026-10-05", "start_time": "08:00:00", "end_time": "08:50:00",
  "subject_name": "Mathematik", "status": "abwesend", "excuse_id": 2, "excuse_status": "pending" }

// ExcuseOut
{ "id": 2, "student_id": 3, "student_name": "Test Schueler", "class_name": "4A",
  "date_from": "2026-10-05", "date_to": "2026-10-12", "reason": "Krank", "status": "rejected",
  "teacher_comment": "Bitte Arztbestätigung", "reviewed_by": 2, "reviewed_by_name": "Anna Lehrer",
  "reviewed_at": "2026-10-29T21:30:00", "submitted_at": "2026-10-29T20:00:00", "absences": [ AbsenceOut, ... ] }
```

- `date_from` / `date_to` setzt die API selbst (erste und letzte Stunde).
- `class_name` ist bei `/excuses/me` `null` (nur beim Klassenvorstand gefüllt).
- Wird eine abgelehnte Stunde neu eingereicht, wandert sie zur neuen Entschuldigung; die alte, abgelehnte
  zeigt dann weniger (oder keine) Stunden.
- Bearbeiten geht nur einmal (`pending` → `accepted`/`rejected`), danach `409`.
- Testdaten (`python -m scripts.seed`): Klassenvorstand der 4A ist `alehrer`, `tschueler` hat 3 Fehlstunden
  (05.10. abwesend, 12.10. verspätet, 19.10. abwesend).

## Registrierung nur für SchülerInnen (V2.7)

Vorher konnte sich jeder mit `"role": "lehrkraft"` selbst ein Lehrer-Konto anlegen und damit Noten eintragen.
Jetzt gilt:

| Methode + Pfad | Wer | Antwort |
|---|---|---|
| `POST /auth/register` | alle | nur SchülerIn. `role` darf fehlen (= `schueler`) · `"lehrkraft"` → `403` · `"admin"` → `422` |
| `POST /users` | nur admin | Body wie Register, `role`: `"schueler"` oder `"lehrkraft"` → `201` UserOut · `409` doppelt |

→ Auf der Registrierungsseite die Auswahl „Lehrkraft“ bitte entfernen (oder einfach kein `role` mitschicken).
Lehrkräfte legt der Admin an, z. B. über eine eigene Admin-Seite mit `POST /users`.

## Anwesenheit pro Stunde (V2.8)

**Wie eine Stunde im Schema aussieht** (keine Änderung nötig, gibt es seit V4.2):
`timetable` (class_subject_id + weekday `Mo`–`Fr` + start_time/end_time) + Datum = Zeile in `lessons`.
`attendance` hängt an `lessons.id` (`UNIQUE (student_id, lesson_id)`), nicht direkt an class_subject/date/start_time.
Die API rechnet `class_subject_id + date + start_time` selbst in die richtige Stunde um.
**Voraussetzung:** Das Fach muss an diesem Wochentag zu dieser Uhrzeit einen Eintrag im Stundenplan (`timetable`) haben.

| Methode + Pfad | Rolle | Antwort |
|---|---|---|
| `GET /attendance/slots?class_subject_id=1&date=2026-10-05` | Lehrkraft des Fachs, admin | Stunden laut Stundenplan an dem Tag: `[{timetable_id, weekday, start_time, end_time, room}]` (für die Auswahl von `start_time`) |
| `GET /attendance?class_subject_id=1&date=2026-10-05&start_time=08:00` | Lehrkraft des Fachs, admin | `LessonAttendanceOut` · `404` keine Stunde laut Stundenplan · `400` Wochenende |
| `PUT /attendance` | Lehrkraft des Fachs, admin | Body unten → `200 LessonAttendanceOut` (neuer Stand) |
| `GET /attendance/history?class_subject_id=1` | Lehrkraft des Fachs, admin | `[{lesson_id, date, start_time, end_time, present_count, absent_count, late_count}]`, neueste zuerst |

```json
// PUT /attendance
{ "class_subject_id": 1, "date": "2026-10-05", "start_time": "08:00",
  "entries": [ { "student_id": 3, "status": "abwesend" }, { "student_id": 9, "status": "anwesend" } ] }

// LessonAttendanceOut
{ "class_subject_id": 1, "date": "2026-10-05", "start_time": "08:00:00", "end_time": "08:50:00", "room": "A101",
  "lesson_id": 2, "cancelled": false,
  "students": [ { "student_id": 3, "first_name": "Test", "last_name": "Schueler", "username": "tschueler",
                  "status": "abwesend", "excuse_id": null, "enrolled": true } ] }
```

- `status` in `students`: `null` = noch nicht erfasst. `lesson_id: null` = für die Stunde gibt es noch gar nichts.
- Erlaubte Status: `anwesend`, `abwesend` und zusätzlich `verspaetet` (gibt es im Schema schon).
- Upsert: nur die mitgeschickten SchülerInnen werden angelegt/geändert, die anderen bleiben, wie sie sind.
- Wird jemand auf `anwesend` gesetzt, wird `excuse_id` auf `null` gesetzt (gilt auch für das alte `POST /attendance`).
- Fehler: `400` SchülerIn nicht im Fach / doppelt in der Liste / Datum in der Zukunft · `403` nicht mein Fach · `422` falscher Status oder leere Liste.
- Wer aus dem Fach ausgetragen wurde, aber für die Stunde schon einen Eintrag hat, kommt mit `"enrolled": false` mit.
- Testdaten: Mathe 4A (class_subject 1 lokal) hat Montag 08:00, erfasst am 05.10., 12.10., 19.10., 26.10. und 02.11.

## Username und Passwort ändern (V2.10)

| Methode + Pfad | Body | Antwort |
|---|---|---|
| `PATCH /users/me` | `{ "email": "..." }`, `{ "username": "..." }` oder beides | `200` UserOut · `409` E-Mail/Username vergeben · `422` ungültig oder leerer Body |
| `POST /users/me/password` | `{ "current_password": "...", "new_password": "..." }` | `204` · `400` aktuelles Passwort falsch · `422` neues Passwort unter 8 Zeichen · `429` zu viele Versuche (10/min) |

- Username: 3–50 Zeichen, Leerzeichen am Rand werden entfernt (wie bei Register).
- Der Login-Token bleibt nach einem Username-Wechsel gültig (er enthält die User-ID).
- Nach einer Passwortänderung bleiben schon ausgestellte Tokens bis zu ihrem Ablauf gültig (JWT kann man nicht einzeln sperren).

## Anhänge zu Entschuldigungen (V2.11, Schema V4.9)

| Methode + Pfad | Wer | Antwort |
|---|---|---|
| `POST /excuses/{id}/attachments` (multipart, Feld `file`) | SchülerIn, der die Entschuldigung gehört | `201 {id, original_name, size_bytes}` · `400` Typ/Inhalt falsch oder leer · `413` über 5 MB · `409` schon bearbeitet oder schon 3 Anhänge · `404` nicht deine |
| `GET /excuses/{id}/attachments/{att_id}/download` | SchülerIn selbst, Klassenvorstand, admin | Datei (attachment, Originalname) · `404` sonst |
| `DELETE /excuses/{id}/attachments/{att_id}` | SchülerIn selbst, nur solange `pending` | `204` · `409` schon bearbeitet |

- Erlaubt: PDF, JPG, PNG. Geprüft wird die Endung **und** der Dateiinhalt (eine umbenannte .exe als .pdf → `400`).
- `ExcuseOut` hat jetzt `"attachments": [{id, original_name, size_bytes}]` (bei `/excuses/me` und `/excuses/class-teacher`).
- Ablauf in der WebApp: zuerst `POST /excuses` (liefert die `id`), dann die Dateien einzeln an `/excuses/{id}/attachments`.
- Download wie beim Profilbild über eine SvelteKit-Route weiterreichen (braucht den Token).
- DELETE ist zusätzlich dazugekommen, damit SchülerInnen eine falsche Datei wieder entfernen können.

## Stundenplan-Verwaltung (V2.12, Schema V4.11)

**Raster** (fest in `app/core/config.py`): 1 07:45–08:30 · 2 08:35–09:20 · 3 09:35–10:20 · 4 10:25–11:10 ·
5 11:20–12:05 · 6 12:10–12:55 · 7 13:00–13:45 · 8 13:50–14:35 · 9 14:40–15:25 · 10 15:30–16:15 · 11 16:20–17:05

Eine Zeile in `timetable` pro Periode (Doppelstunde = 2 Zeilen), Uhrzeiten immer aus dem Raster.
Neu: `valid_from` / `valid_to` – ein Eintrag gilt an einem Datum, wenn `valid_from <= Datum` und
(`valid_to` leer oder `>= Datum`). Alte Einträge gelten ab dem ersten Schultag (03.09.).

| Methode + Pfad | Wer | Antwort |
|---|---|---|
| `GET /timetable/periods` | alle | `[{period, start, end}]` |
| `GET /timetable/week?user_id=&date=` | eigener User, admin alle | `{week_start, lessons: [...], calendar: [...]}` |
| `GET /timetable/class/{class_id}` | admin | heute gültige Zeilen der Klasse |
| `POST /timetable` | admin | `201` Liste der neuen Zeilen · `409` Konflikt (englischer Text) · `404` Fach · `422` |
| `DELETE /timetable/{id}` | admin | `204` · `404` |
| `PATCH /classes/{id}` `{class_teacher_id: 12 \| null}` | admin | `200` ClassOut · `400` keine Lehrkraft · `422` Feld fehlt |
| `GET /users?role=lehrkraft` | admin | `[{id, first_name, last_name, username}]` |

```json
// GET /timetable/week  (date darf jeder Tag sein, wird auf Montag gerechnet)
{ "week_start": "2026-11-16",
  "lessons": [ { "lesson_id": 123, "date": "2026-11-16", "period": 1, "start_time": "07:45", "end_time": "08:30",
                 "class_subject_id": 11, "subject": "Test", "class_name": "TEST",
                 "teacher": "Lehrer", "teacher_username": "alehrer", "room": "TEST", "cancelled": false } ],
  "calendar": [ { "date": "2026-11-18", "day_type": "info", "has_lessons": true,
                  "timetable_weekday": null, "note": "Sprechtag" } ] }

// GET /timetable/class/{id} und Antwort von POST
[ { "id": 5, "class_subject_id": 11, "weekday": "Mo", "period": 1, "start_time": "07:45", "end_time": "08:30",
    "room": "TEST", "subject": "Test", "teacher": "Lehrer", "teacher_username": "alehrer" } ]

// POST /timetable
{ "class_subject_id": 11, "weekday": "Mo", "period_from": 1, "period_to": 2, "room": "PR3" }
```

- `teacher` = **Nachname** der Lehrkraft (ein Kürzel wie „CER“ gibt es in der Datenbank nicht), zusätzlich `teacher_username`.
- `period` ist `null` bei alten Einträgen, deren Uhrzeit nicht ins Raster passt (z. B. Joriks Sim-Stunden 08:00–08:50).
- **Wochenansicht:** SchülerIn sieht die Fächer, in denen sie eingetragen ist (`class_subject_students`, also auch Gruppen), Lehrkraft die eigenen. `calendar` enthält **alle** Kalendereinträge der Woche (statt `days_off`), auch Sprechtage und getauschte Tage. Freie Tage: `has_lessons: false`.
- **Konflikte** (`409`, `detail` 1:1 anzeigbar) – geprüft über **überlappende Uhrzeiten**, nur mit Einträgen, die heute oder später noch gelten:
  - `"alehrer already teaches class 4A in period 2"`
  - `"Room K22 is already used by class 5B in period 3"` (Groß/Klein egal)
  - `"Max Muster is already in INSY in period 2"`
  - `"SEW for class 4A already has a lesson on Mo in period 1"` (gleiches Fach doppelt)
  - Parallele Fächer derselben Klasse (Gruppen) sind erlaubt, solange sich Lehrkraft, Raum und SchülerInnen nicht überschneiden.
- **POST** legt die Zeilen ab heute an und erzeugt gleich die Unterrichtsstunden bis zum Ende des Schuljahres (bei 5. Klassen bis 30.04.), Feiertage/Ferien werden übersprungen, getauschte Tage beachtet.
- **DELETE:** Hat der Eintrag schon Anwesenheiten → er endet gestern (`valid_to`), die Geschichte bleibt. Sonst wird er wirklich gelöscht. In beiden Fällen verschwinden künftige Stunden ohne Anwesenheit. Ändern = DELETE aller Zeilen des Blocks + POST.
- Angepasst: `GET /timetable/{user_id}` liefert nur heute gültige Einträge (mit `period`), `GET /attendance/slots` nur die an dem Datum gültigen (mit `period`).
- `ClassOut` (`/classes`, `/classes/{id}`) hat jetzt `class_teacher_id` und `class_teacher_name`.


## Passwort vergessen (V2.13, Schema V4.12)

Die API verschickt die Mails selbst über den eigenen Mailserver (Absender `EduDevice <noreply@edudevice.htl-cloud.com>`).
Die WebApp braucht zwei Seiten: „Passwort vergessen“ (E-Mail eingeben) und `/reset-password` (neues Passwort setzen).

| Endpunkt | Body | Antwort |
|---|---|---|
| `POST /auth/password-reset/request` | `{ "email": "..." }` | **immer** `202` `{ "detail": "Wenn es ein Konto mit dieser E-Mail-Adresse gibt, wurde ein Link verschickt." }` · `429` zu viele Versuche (3/min) |
| `POST /auth/password-reset/confirm` | `{ "token": "...", "new_password": "..." }` | `204` · `400` Link ungültig, abgelaufen oder schon benutzt · `422` Passwort unter 8 Zeichen |

- Der Link in der Mail sieht so aus: `https://edudevice.htl-cloud.com/reset-password#token=...`
  Der Token steht **nach `#`**, nicht als `?token=`. Grund: der Teil nach `#` wird vom Browser nie an einen Server
  geschickt und landet in keinem Log. Die Seite `/reset-password` liest ihn deshalb **im Browser** aus
  (`new URLSearchParams(location.hash.slice(1)).get("token")`, z. B. in `onMount`) und schickt ihn mit dem
  neuen Passwort an `/confirm`.
- Die Antwort von `/request` ist absichtlich immer gleich, auch wenn es die Adresse nicht gibt. Bitte genau diesen Text anzeigen
  und **nicht** „Konto nicht gefunden“, sonst kann man herausfinden, welche Adressen registriert sind.
- Ein Link gilt **30 Minuten** und nur **einmal**. Pro Konto werden höchstens 3 Mails pro Stunde verschickt.
- Nach jeder Passwortänderung (über den Link oder über `POST /users/me/password`) bekommt der Benutzer eine
  Hinweis-Mail „Dein Passwort wurde geändert“.
- Nach dem Zurücksetzen auf die Login-Seite weiterleiten. Schon ausgestellte Tokens bleiben bis zu ihrem Ablauf gültig.


## Räume (V2.14, Schema V4.14)

Räume sind jetzt eine eigene Tabelle. Der Stundenplan verweist mit `room_id` darauf, ein neuer Name erscheint sofort überall.
Alle alten Raum-Texte wurden übernommen (gleiche Namen mit anderer Groß/Kleinschreibung zu einem Raum zusammengelegt, Joriks „SIM“ ist ein eigener Raum).

| Endpunkt | Wer | Body / Query | Antwort |
|---|---|---|---|
| `GET /rooms` | admin | – | `[{id, name, capacity}]`, natürlich sortiert (K2 vor K10) |
| `POST /rooms` | admin | `{name, capacity?}` | `201` Raum · `409` `"Room K22 already exists"` (Groß/Klein egal) · `422` Name leer/zu lang, capacity nicht 1–500 |
| `PUT /rooms/{id}` | admin | `{name, capacity?}` | `200` Raum · `404` · `409` Name vergeben |
| `DELETE /rooms/{id}` | admin | – | `204` · `409` `"Room K22 is still used in the timetable"` (auch beendete Einträge zählen, die Geschichte bleibt) |
| `GET /rooms/availability` | admin | `?weekday=Di&period_from=3&period_to=4&ignore=12,13` | alle Räume `[{id, name, capacity, taken_by}]`, `taken_by` = Klassenname oder `null` |
| `GET /rooms/{id}/week` | lehrkraft, admin | `?date=2026-12-07` | gleiche Form wie `GET /timetable/week` |

- `availability` zählt nur Einträge, die heute oder später noch gelten. `ignore` = timetable-IDs des Blocks, den der Admin gerade bearbeitet.
- `POST /timetable` nimmt jetzt `room_id` (optional) statt `room`. Ein unbekannter Raum → `422 "Room not found"`. Das Feld `room` (Text) wird ignoriert.
- Konflikt-Text wie bisher: `"Room K22 is already used by class 5B in period 3"`, geprüft über `room_id`.
- Alle Stundenplan-Antworten (`/timetable/week`, `/timetable/class/{id}`, `/timetable/{user_id}`, Antwort von `POST /timetable`) haben `room_id` **und** `room` (Name).

## Gruppen X/Y und Wahlfächer (V2.14, Schema V4.15) – VERALTET, siehe „Gruppen allgemein (V2.16)“

Gruppe X/Y ist fix pro Klasse, das Wahlfach (MED/NWTK/SYT) fix pro SchülerIn. Wahlfächer gehen über mehrere Klassen.

| Endpunkt | Wer | Body | Antwort |
|---|---|---|---|
| `GET /classes/{id}/groups` | admin | – | `[{student_id, group, elective}]` für alle SchülerInnen der Klasse (`null` = keine) |
| `PUT /classes/{id}/groups` | admin | `{assignments: [{student_id, group, elective}]}` | `200` neue Liste · `400` SchülerIn nicht in dieser Klasse · `422` ungültige Gruppe/Wahlfach |
| `POST /subjects` | lehrkraft | `{class_id, name, group, class_ids}` | `201` · `409` gibt es schon · `400` mehrere Klassen bei einem Nicht-Wahlfach |

- `group`: `null` = ganze Klasse, `X`/`Y` = Gruppe der Klasse, `MED`/`NWTK`/`SYT` = Wahlfach. `class_ids` nur bei Wahlfächern mehrere (die `class_id` ist immer dabei, alle Klassen im selben Schuljahr).
- Gleiches Fach für X und Y geht („D für X bei PAE“ + „D für Y bei KOH“). Dasselbe Fach zweimal für die ganze Klasse → `409`. Ein Wahlfach, das eine der Klassen schon hat → `409`.
- **SchülerInnen kommen automatisch:** X/Y → alle der Klasse mit dieser Gruppe, Wahlfach → alle mit diesem Wahlfach aus **allen** beteiligten Klassen.
  `PUT .../groups` zieht die Listen sofort nach (rein und raus). Bei Gruppen- und Wahlfächern liefert `addable-students` deshalb `[]`, und `DELETE /subjects/{id}/students/{sid}` antwortet `400`. Die Liste ändert man über die Zuordnung in der Klasse.
- Neue SchülerIn in einer Klasse (`POST /classes/{id}/students`) kommt nur in die Fächer für die ganze Klasse, Gruppe und Wahlfach erst mit `PUT .../groups`. Entfernen nimmt sie auch aus den Wahlfächern.
- `SubjectOut` hat `group` und `class_names` (Liste, bei Wahlfächern mehrere, sonst die eine Klasse). `class_name` bleibt die Hauptklasse.
- `GET /timetable/class/{id}` enthält auch Wahlfach-Stunden, an denen die Klasse beteiligt ist. `/timetable/week` und `/timetable/class/{id}` haben `group` pro Zeile.
- `GET /timetable/{user_id}` für SchülerInnen: nur Fächer, in denen sie eingetragen sind, also nur die eigene Gruppe und das eigene Wahlfach.

## Fachbild (V2.14, Schema V4.13)

| Endpunkt | Wer | Antwort |
|---|---|---|
| `PUT /subjects/{cs_id}/image` | Lehrkraft des Fachs, admin | multipart `file` (JPG/PNG/WebP, max. 2 MB) → `200` SubjectOut · `400` kein gültiges Bild · `403` · `413` zu groß |
| `DELETE /subjects/{cs_id}/image` | Lehrkraft des Fachs, admin | `204` (auch wenn keins da ist) |
| `GET /subjects/{cs_id}/image` | alle, die das Fach sehen dürfen | `image/webp` 256×256 · `404` kein Bild oder kein Zugriff |

- `SubjectOut.image` = Dateiname mit Zeitstempel (z. B. `"5-1764252000123.webp"`), sonst `null`. Er wechselt bei jedem neuen Bild, also kann `?v=` lange gecacht werden.


## Farbe pro Fach (V2.16, Schema V4.18)

| Endpunkt | Wer | Body | Antwort |
|---|---|---|---|
| `PATCH /subjects/{cs_id}` | admin | `{ "color": "#7c3aed" }` oder `{ "color": null }` | `200` SubjectOut · `404` · `422` kein gültiges Hex (`#` + 6 Zeichen 0-9/a-f) |

- Gespeichert wird immer klein (`#7C3AED` → `#7c3aed`). Ohne `color` im Body bleibt die Farbe gleich.
- `color` steht in `SubjectOut` und in allen Stundenplan-Zeilen: `/timetable/week`, `/timetable/class/{id}`,
  `/timetable/{user_id}` (und `/rooms/{id}/week`). `null` = keine Farbe.

## Gruppen allgemein (V2.16, Schema V4.19)

Admin legt Gruppen frei an, die Lehrkraft wählt beim Fach eine. Eine Gruppe kann SchülerInnen aus allen Klassen haben.
**Wer ist in einem Fach?** SchülerInnen aus allen beteiligten Klassen – und wenn `group_id` gesetzt ist, nur die
Mitglieder dieser Gruppe. Beispiele: Mathe 4A = Klasse 4A ohne Gruppe · D für X = Klasse 4A + Gruppe „X“ ·
MED = Klassen 5A + 5B + Gruppe „MED“. Die bisherigen X, Y, MED, NWTK, SYT sind jetzt ganz normale Gruppen
(die Migration hat die Zuordnungen übernommen).

| Endpunkt | Wer | Body | Antwort |
|---|---|---|---|
| `GET /groups` | admin, lehrkraft | – | `[{id, name, member_count}]` nach Name |
| `POST /groups` | admin | `{ "name": "Robotik" }` | `201` · `409` Name gibt es schon (Groß/klein egal) · `422` leer/über 50 Zeichen |
| `PATCH /groups/{id}` | admin | `{ "name": "..." }` | `200` · `404` · `409` |
| `DELETE /groups/{id}` | admin | – | `204` · `404` · `409` noch Fächer mit dieser Gruppe |
| `GET /groups/{id}/members` | admin | – | `[{student_id, first_name, last_name, class_name}]` |
| `PUT /groups/{id}/members` | admin | `{ "student_ids": [3, 7, 12] }` | `200` neue Liste · `400` eine ID ist keine SchülerIn. Setzt die Mitglieder **genau** so und zieht alle Fächer mit dieser Gruppe nach |
| `POST /subjects` | lehrkraft | `{ "class_id": 4, "name": "MED", "group_id": 3, "class_ids": [4, 5] }` | `201` · `400` Klasse/Gruppe gibt es nicht · `409` gleiches Fach mit gleicher Gruppe (oder beide ohne) in einer der Klassen schon da |

- `class_ids` ist jetzt bei **jedem** Fach erlaubt (nicht nur Wahlfächer), `class_id` ist immer dabei.
- `SubjectOut` und alle Stundenplan-Zeilen haben `group_id` + `group_name` (`null` = ganze Klasse(n)).
- Fach ohne Gruppe: Lehrkraft kann wie bisher SchülerInnen hinzufügen/entfernen. Fach mit Gruppe: die Liste kommt
  aus den Mitgliedern (`addable-students` ist leer, Entfernen gibt `400`).
- Kommt eine SchülerIn neu in eine Klasse, landet sie automatisch in den Fächern ohne Gruppe und in den Fächern mit
  Gruppe, in der sie schon Mitglied ist.
- **Übergang:** Das alte Feld `group` (Name) in SubjectOut/Stundenplan, `"group": "X"` bei `POST /subjects` und
  `GET/PUT /classes/{id}/groups` funktionieren noch (übersetzt auf die Gruppen X/Y/MED/NWTK/SYT), damit die
  WebApp bis zur Umstellung läuft. Sag Bescheid, wenn du umgestellt hast, dann entferne ich sie.
