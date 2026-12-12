You are transcribing the opening of one entry in a scanned 1906 dictionary (Brown-Driver-Briggs, *A Hebrew and English Lexicon of the Old Testament*) from the printed page. Work only in this folder. Do not use the network. Do not read any file outside this folder.

Entry: headword {headword}, beginning on printed page {page}. The page image is attached and is also at ./pages/p{page}.jpg. The page has two columns. The entry's digitised text begins «{opening}» and continues with its part-of-speech mark (such as n.m., vb., adj.). In dictionary order it comes after the entry headed {previous} and before the entry headed {next}. Several entries can share a headword (numbered I., II., …): use the opening and the neighbours to find the right one.

Task: report how the print sets the words of the entry's opening.
1. Transcribe the opening from its first character through the 15th word after the part-of-speech mark (or to the end of the entry if sooner), as printed. Mark heavy bold type **like this**, italic *like this*, superscript ^{like this}. Give the headword as printed; later Hebrew may be given as [Hebrew]. The words after the mark are used to check that you read the right entry: transcribe all 15.
2. Give the part-of-speech mark exactly as printed, all of it: where the print joins two (such as n.f. et m., or n.m. and f.), give both with the word joining them, leaving out a frequency note or citation printed between them.
3. For each word (or sign, superscript run or citation) after the whole mark, through the 15th (the same words as in your transcription), give its type weight compared with the type around it: "heavy" (as heavy as the part-of-speech mark; stem names such as Qal or Niph. and sense numbers are usually this heavy), "medium" (visibly heavier than the running text but lighter than the mark), "roman" (the same as the running text, e.g. "cf.", "Ar.", book names in citations), "italic", "hebrew", "superscript", or "unsure".

Zoom: crop and enlarge the image with `sips` or Python into ./work/ and view the crops; compare stroke thickness word by word with nearby running text and with the mark. Small differences matter: judge each word on its own, including short words such as "of", "or", "and", "the".

Write ONLY a JSON object to ./out/{key}.json and also print it as your final message:
{"key": "{key}", "found": true | false, "page": {page}, "column": "left" | "right", "opening": "...", "mark": "...", "after": [{"word": "...", "weight": "..."}], "confidence": "high" | "medium" | "low", "notes": "..."}
