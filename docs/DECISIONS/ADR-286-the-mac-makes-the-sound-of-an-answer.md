# ADR-286 The Mac makes the sound of an answer

- **Context:** The operator, 2026-12-26: "now it is writing fine but not speaking the same whole sentence" (it read only the date). Measured on their Mac: `say -v Lekha` spoke the sentence whole 8 times of 8 (9.5 s), and a separate Chrome 14 of 14. So the cause was **not found**: it needs their own Chrome after their real microphone. On one page load Chrome also listed no Hindi voice of ours at first, which left an answer unread with no word said.
- **Options:** (a) wait 150 ms after stopping a reading (made no difference when measured); (b) log and ask them again; (c) make the sound with `say` and play it as a file.
- **Choice:** (c). `assistant/mac_voice.py` and `/api/assistant/say`; the page plays the pieces in order. The browser's voice reads what the Mac cannot, and is waited for up to a second.
- **Why:** A finished file has all its words, and its end is known. A voice of the other language is never used: an English one reads only the figures of a Hindi sentence.
- **Cost if wrong:** If the cut is in the sound device after the microphone closes, a file is cut too; then look there next. The sound starts a little later, by the time `say` needs.
