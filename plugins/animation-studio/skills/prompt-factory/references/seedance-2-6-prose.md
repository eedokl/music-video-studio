# Seedance 2.6 prompts: plain prose with time anchors

Reference of the prompt-factory block. Open it when the user asks for a **Seedance 2.6** prompt written by hand (a
free scene, a short comedy, a dialogue). For Seedance 2.5 the STAGE/SHOT template of `seedance-prompting.md` stays;
for sung takes in a film project `compose.py --engine seedance` wins over both.

Status (2026-12-20): two prompts the user collected as good Seedance 2.6 prompts, quoted in full below. No takes of
our own with 2.6 yet. The rules on this page are defaults drawn from these two examples; what real takes show goes
into the lessons section at the end, a fault into `assets/rules.toml`, a liked take into `bestof.py add`.
`seedance.py` of the ai-video block still sends with the 2.5 model (`seedance_2_5`); the 2.6 model name on the
Higgsfield CLI is not checked yet.

## The form

1. **Opening paragraph:** genre and look in one sentence ("Fotorealistische Live-Action-Kurzkomödie, deutsche
   Dialoge."), then the cast. Each character gets **one costume mark that reads in a wide shot** (dark coat, green
   scarf, red cardigan, striped pyjamas), no facial features. Several characters: "Dieselben vier Personen
   durchgehend: ...".
2. **Body:** the story in paragraphs, one per act or beat, each starting with a time anchor.
   - Few acts, the camera carries the scene: anchors only at the act boundaries ("Ab Sekunde 5 ...", "Ab Sekunde
     22 ..."); the model times the rest.
   - Many beats, dialogue, several characters: every beat gets its window ("0–7 s:", "7–11 s:" ...), joined without
     gaps up to the end.
3. **Closing:** the end as direction ("Auf ihrer Reaktion enden.", "Schnitt auf Schwarz.") and a short list of
   exclusions ("Keine Untertitel, keine sichtbaren Marken. Klare Geräusche, klare Dialoge." / "Kein weiterer
   Dialog.").

Written in the language of the film, no block labels, no `CAMERA:` lines, no degrees. Typical length 900–1,500
characters - far below the 2.5 template.

## What the examples do, and why

- **Dialogue inline in quotes, in the film's language,** with a short delivery in front: `leicht außer Atem, betont
  lässig: „Kommt rein.“`. Delivery is a few adjectives, never a narrated stage direction.
- **Camera as concrete pictures, not terms:** "rast seitlich mit ihr durch die Wohnung", "geht tief neben dem
  Couchtisch mit", "folgt einem einzelnen Socken kurz in Zeitlupe bis in den Wäschekorb. Sofort zurück ins normale
  Tempo."
- **Camera as contrast, with its limit written:** "Dynamische Kamera nur beim Aufräumen. Danach abrupt Stille und
  ruhige Kamera." Say where a style stops, not only where it starts; the change of style can be the joke.
- **In a dialogue scene the cuts carry it:** "Schnitt.", "Innenaufnahme im Flur", "Gegenschuss: nur Klaus in
  Halbnah". Little camera movement is written.
- **Identity sentence where it is at risk:** "Alles zeigt dieselbe Frau im selben Schlafanzug." inside the fast-cut
  passage.
- **Positions pinned across cuts:** "bleibt sichtbar direkt neben ihr stehen" before the reverse shot, "der Mutter,
  die immer noch neben dem Vater steht" in it, "Dieselben Eltern, noch an derselben Stelle nebeneinander" after it.
- **The reveal held back on purpose:** "der Vogel bleibt außerhalb des Bildes" until its beat, then opened with a
  framing word: "Erst jetzt Totale: Neben Klaus steht ...". The change of shot is the punchline. (The 2.5 rule is
  never to name what must stay out; this example names it and ties it to one shot - watch the takes.)
- **A prop announces the reveal:** Klaus hands over "die Leine" while the bird is still out of frame.
- **The impossible thing plain and real:** "ein lebensechter Vogelstrauß mit dezentem weinrotem Stoffhalsband" - one
  small concrete detail makes it look owned, "dezent" keeps it from turning into a costume.
- **Logic the model cannot infer is shown:** "Klaus fährt allein los, der Beifahrersitz ist leer."
- **Text in the picture:** one short message, "gut lesbar"; one readable text per clip.
- **Exclusions only at the end, short.** No long negative list.

## What carries over from 2.5

Written as prose instead of blocks, these still hold:
- one event and its consequence per beat, at most one or two events a second;
- a line's window fits about 2.5 words a second (Seedance speaks slower than the lines given: plan about 5 s of
  speech in 8 s, ai-video `seedance.md` "Spoken scenes");
- the windows join and add up to the length;
- the first moment is already in action ("liegt abends auf dem Sofa ... Das Handy vibriert.");
- `@Image1` / `@Audio1` tags as in `seedance-prompting.md` when references are attached;
- designs stay original, no real brands or people (the closing "keine sichtbaren Marken").

`factory.py lint` checks the prompt JSON of a project; a free prose prompt is checked by hand with the list below.

## Checklist

1. First sentence: photoreal / live action, genre, language of the dialogue?
2. Every character with one costume mark that reads in a wide shot; "dieselben ... durchgehend" for several?
3. Time anchors at every act (few acts) or every beat (many beats), joined and adding up?
4. Every line in quotes, in the film's language, with a short delivery, fitting its window?
5. Camera written as pictures, and where a camera style ends?
6. Positions pinned before, in and after every reverse shot?
7. The reveal held back until its beat and opened with a framing word?
8. Ending as direction, then "Keine Untertitel" and the other exclusions, short?

## Example 1: one character, the camera carries the joke (30 s)

```text
Fotorealistische Live-Action-Kurzkomödie, deutsche Dialoge. Eine Frau im gestreiften Schlafanzug liegt abends auf dem Sofa in ihrer chaotischen Wohnung. Das Handy vibriert. Eine einzige gut lesbare Nachricht: „Wir sind schon unten.“ Sie schaut vom Handy auf verstreute Wäsche und einen vollen Couchtisch. Die Türklingel ertönt. Sie springt auf.

Ab Sekunde 5 wird das Aufräumen wie eine ernste Actionszene inszeniert: Die Kamera rast seitlich mit ihr durch die Wohnung, geht tief neben dem Couchtisch mit, als sie Kleinkram in einen Korb fegt, und folgt einem einzelnen Socken kurz in Zeitlupe bis in den Wäschekorb. Sofort zurück ins normale Tempo. Sie drückt eine überfüllte Schranktür mit der Schulter zu. Alles zeigt dieselbe Frau im selben Schlafanzug. Dynamische Kamera nur beim Aufräumen. Danach abrupt Stille und ruhige Kamera.

Ab Sekunde 22 öffnet sie die Wohnungstür, leicht außer Atem, betont lässig: „Kommt rein.“ Draußen steht ihre Freundin mit dem Autoschlüssel: „Wieso rein? Wir holen dich doch ab.“ Kurze Pause. Die Freundin schaut auf den Schlafanzug: „Willst du so mitkommen?“ Schnitt auf Schwarz. Keine Untertitel, keine sichtbaren Marken. Klare Geräusche, klare Dialoge.
```

## Example 2: four characters, cuts and a held-back reveal (30 s)

The pun: "Strauß" is a bouquet and an ostrich.

```text
Fotorealistische Live-Action-Weihnachtskomödie mit deutschem Dialog. Dieselben vier Personen durchgehend: Klaus im dunklen Mantel, seine Frau mit grünem Schal, ihr Vater im Strickpullover, ihre Mutter in roter Strickjacke.

0–7 s: Im parkenden Auto fragt sie: „Hast du an den Strauß für Mama gedacht?“ Klaus am Lenkrad: „Mist. Geh du schon mal rein.“

7–11 s: Schnitt. Sie steht bereits auf der Haustreppe. Klaus fährt allein los, der Beifahrersitz ist leer.

11–17 s: Drinnen fragt ihr Vater am Tisch: „Wo ist Klaus?“ Sie: „Der holt noch schnell 'nen Strauß für Mama.“ Es klingelt. Der Vater steht auf.

17–22 s: Innenaufnahme im Flur. Die Mutter öffnet die Haustür; der Vater kommt vom Esszimmer hinzu und bleibt sichtbar direkt neben ihr stehen. Beide schauen nach draußen. Gegenschuss: nur Klaus in Halbnah, der Vogel bleibt außerhalb des Bildes.

22–27 s: Klaus lächelt warm und reicht der Mutter, die immer noch neben dem Vater steht, stolz die Leine: „Für dich. Ich hab noch einen bekommen.“ Erst jetzt Totale: Neben Klaus steht ein lebensechter Vogelstrauß mit dezentem weinrotem Stoffhalsband.

27–30 s: Dieselben Eltern, noch an derselben Stelle nebeneinander, starren verdutzt auf den Vogel. Auf ihrer Reaktion enden. Kein weiterer Dialog, keine Untertitel.
```

## Lessons from real 2.6 takes

None yet.
