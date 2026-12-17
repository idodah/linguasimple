# Hebrew speech evaluation (text)

20 cases from `eval_data/hebrew_speech/cases.jsonl` (10 sentences, plain and vocalized). Measured on this machine (CPU), models loaded before timing. Text metrics describe the speech text sent to TTS, not the audio. See the module docstring for definitions. – = not applicable (e.g. no RenikudPlus run, no vocalized input).

| condition | variant | pronunciation (words) | homographs/targets | stress | IPA exact | content kept | normalized | given nikud kept | conflicts | no model run | ms/text (normalize + nikud) | API calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gemini_raw | plain | 0% (24) | 0% (19) | – | – | 100% | 70% | – | 0 | 0 | 0 (0 + 0) | 0 |
| gemini_raw | vocalized | 75% (24) | 63% (19) | – | – | 100% | 70% | 100% | 0 | 0 | 1302 (0 + 0) | 0 |
| gemini_raw | all | 38% (48) | 32% (38) | – | – | 100% | 70% | 100% | 0 | 0 | 651 (0 + 0) | 0 |
| dicta | plain | 88% (41) | 63% (19) | – | – | 100% | 90% | – | 0 | 0 | 1840 (713 + 1039) | 0 |
| dicta | vocalized | 100% (41) | 89% (19) | – | – | 100% | 90% | 100% | 0 | 6 | 1375 (610 + 316) | 0 |
| dicta | all | 94% (82) | 76% (38) | – | – | 100% | 90% | 100% | 0 | 6 | 1608 (662 + 678) | 0 |
| renikud | plain | 100% (41) | 89% (19) | 100% | 100% | 100% | 90% | – | 0 | 0 | 1444 (530 + 740) | 0 |
| renikud | vocalized | 100% (41) | 89% (19) | 100% | 92% | 100% | 90% | 100% | 0 | 6 | 1479 (446 + 271) | 0 |
| renikud | all | 100% (82) | 89% (38) | 100% | 98% | 100% | 90% | 100% | 0 | 6 | 1461 (488 + 506) | 0 |
| dicta_renikud | plain | 100% (41) | 89% (19) | 100% | 100% | 100% | 90% | – | 7 | 0 | 3525 (1187 + 2155) | 0 |
| dicta_renikud | vocalized | 100% (41) | 89% (19) | 100% | 92% | 100% | 90% | 100% | 4 | 6 | 1886 (467 + 644) | 0 |
| dicta_renikud | all | 100% (82) | 89% (38) | 100% | 98% | 100% | 90% | 100% | 11 | 6 | 2705 (827 + 1399) | 0 |
| dicta_renikud_keep_dicta | plain | 88% (41) | 63% (19) | 100% | 100% | 100% | 90% | – | 7 | 0 | 3916 (1359 + 2308) | 0 |
| dicta_renikud_keep_dicta | vocalized | 100% (41) | 89% (19) | 100% | 92% | 100% | 90% | 100% | 4 | 6 | 1799 (451 + 601) | 0 |
| dicta_renikud_keep_dicta | all | 94% (82) | 76% (38) | 100% | 98% | 100% | 90% | 100% | 11 | 6 | 2857 (905 + 1455) | 0 |
| dicta_renikud_stress | plain | 100% (41) | 89% (19) | 100% | 100% | 100% | 90% | – | 7 | 0 | 3424 (1372 + 1857) | 0 |
| dicta_renikud_stress | vocalized | 100% (41) | 89% (19) | 100% | 92% | 100% | 90% | 100% | 4 | 6 | 1814 (448 + 621) | 0 |
| dicta_renikud_stress | all | 100% (82) | 89% (38) | 100% | 98% | 100% | 90% | 100% | 11 | 6 | 2619 (910 + 1239) | 0 |

Notes: pronunciation counts only words aligned with the gold; gemini_raw is not normalized, so sentences 6-8 (digits, acronyms) do not align and are not counted, and a word without nikud counts as wrong (the TTS engine must guess it; only listening shows what it does). IPA exact compares RenikudPlus's own reading, before explicit nikud is merged back, so it can differ from the speech text. Gold vocalizations and IPA were written for this suite and should be checked by a native speaker; 10 sentences are too few for significance.

Model load (first text, includes download check): 
- gemini_raw: 0.0 s
- dicta: 17.4 s
- renikud: 2.3 s
- dicta_renikud: 5.0 s
- dicta_renikud_keep_dicta: 6.3 s
- dicta_renikud_stress: 8.7 s

## Speech text per case

| case | condition | speech text | wrong words |
|---|---|---|---|
| s01-plain | gemini_raw | הספר קרא ספר. | הספר, קרא, ספר |
| s01-plain | dicta | הַסֵּפֶר קָרָא סֵפֶר. | הספר |
| s01-plain | renikud | הַסַפַּר קַרַא סֶפֶר. | – |
| s01-plain | dicta_renikud | הַסַפַּר קָרָא סֵפֶר. | – |
| s01-plain | dicta_renikud_keep_dicta | הַסֵּפֶר קָרָא סֵפֶר. | הספר |
| s01-plain | dicta_renikud_stress | הַסַפַּר קָרָא סֵ֫פֶר. | – |
| s01-vocalized | gemini_raw | הַסַּפָּר קָרָא סֵפֶר. | – |
| s01-vocalized | dicta | הַסַּפָּר קָרָא סֵפֶר. | – |
| s01-vocalized | renikud | הַסַּפָּר קָרָא סֵפֶר. | – |
| s01-vocalized | dicta_renikud | הַסַּפָּר קָרָא סֵפֶר. | – |
| s01-vocalized | dicta_renikud_keep_dicta | הַסַּפָּר קָרָא סֵפֶר. | – |
| s01-vocalized | dicta_renikud_stress | הַסַּפָּר קָרָא סֵפֶר. | – |
| s02-plain | gemini_raw | הספר ספר את הספרים. | הספר, ספר, את, הספרים |
| s02-plain | dicta | הַסֵּפֶר סָפֵּר אֶת הַסְּפָרִים. | הספר, ספר |
| s02-plain | renikud | הַסַפַּר סַפַר אֶת הַסְפַרִים. | – |
| s02-plain | dicta_renikud | הַסַפַּר סַפַר אֶת הַסְּפָרִים. | – |
| s02-plain | dicta_renikud_keep_dicta | הַסֵּפֶר סָפֵּר אֶת הַסְּפָרִים. | הספר, ספר |
| s02-plain | dicta_renikud_stress | הַסַפַּר סַפַר אֶת הַסְּפָרִים. | – |
| s02-vocalized | gemini_raw | הַסַּפָּר סָפַר אֶת הַסְּפָרִים. | – |
| s02-vocalized | dicta | הַסַּפָּר סָפַר אֶת הַסְּפָרִים. | – |
| s02-vocalized | renikud | הַסַּפָּר סָפַר אֶת הַסְּפָרִים. | – |
| s02-vocalized | dicta_renikud | הַסַּפָּר סָפַר אֶת הַסְּפָרִים. | – |
| s02-vocalized | dicta_renikud_keep_dicta | הַסַּפָּר סָפַר אֶת הַסְּפָרִים. | – |
| s02-vocalized | dicta_renikud_stress | הַסַּפָּר סָפַר אֶת הַסְּפָרִים. | – |
| s03-plain | gemini_raw | הספר סיפר גברים במספרת גברים. | הספר, סיפר, גברים, במספרת, גברים |
| s03-plain | dicta | הַסֵּפֶר סִיפֵּר גְּבָרִים בְּמִסְפֶּרֶת גְּבָרִים. | הספר |
| s03-plain | renikud | הַסַפַּר סִיפֶּר גְבַרִים בְּמִסְפֶּרֶת גְבַרִים. | – |
| s03-plain | dicta_renikud | הַסַפַּר סִיפֵּר גְּבָרִים בְּמִסְפֶּרֶת גְּבָרִים. | – |
| s03-plain | dicta_renikud_keep_dicta | הַסֵּפֶר סִיפֵּר גְּבָרִים בְּמִסְפֶּרֶת גְּבָרִים. | הספר |
| s03-plain | dicta_renikud_stress | הַסַפַּר סִיפֵּר גְּבָרִים בְּמִסְפֶּ֫רֶת גְּבָרִים. | – |
| s03-vocalized | gemini_raw | הַסַּפָּר סִיפֵּר גְּבָרִים בְּמִסְפֶּרֶת גְּבָרִים. | – |
| s03-vocalized | dicta | הַסַּפָּר סִיפֵּר גְּבָרִים בְּמִסְפֶּרֶת גְּבָרִים. | – |
| s03-vocalized | renikud | הַסַּפָּר סִיפֵּר גְּבָרִים בְּמִסְפֶּרֶת גְּבָרִים. | – |
| s03-vocalized | dicta_renikud | הַסַּפָּר סִיפֵּר גְּבָרִים בְּמִסְפֶּרֶת גְּבָרִים. | – |
| s03-vocalized | dicta_renikud_keep_dicta | הַסַּפָּר סִיפֵּר גְּבָרִים בְּמִסְפֶּרֶת גְּבָרִים. | – |
| s03-vocalized | dicta_renikud_stress | הַסַּפָּר סִיפֵּר גְּבָרִים בְּמִסְפֶּרֶת גְּבָרִים. | – |
| s04-plain | gemini_raw | אני רוצה ללכת הביתה. | אני, רוצה, ללכת, הביתה |
| s04-plain | dicta | אֲנִי רוֹצָה לָלֶכֶת הַבַּיְתָה. | רוצה |
| s04-plain | renikud | אַנִי רוֹצֶה לַלֶכֶת הַבַּיְתַה. | – |
| s04-plain | dicta_renikud | אֲנִי רוֹצֶה לָלֶכֶת הַבַּיְתָה. | – |
| s04-plain | dicta_renikud_keep_dicta | אֲנִי רוֹצָה לָלֶכֶת הַבַּיְתָה. | רוצה |
| s04-plain | dicta_renikud_stress | אֲנִי רוֹצֶה לָלֶ֫כֶת הַבַּ֫יְתָה. | – |
| s04-vocalized | gemini_raw | אני רוֹצֶה ללכת הביתה. | אני, ללכת, הביתה |
| s04-vocalized | dicta | אֲנִי רוֹצֶה לָלֶכֶת הַבַּיְתָה. | – |
| s04-vocalized | renikud | אַנִי רוֹצֶה לַלֶכֶת הַבַּיְתַה. | – |
| s04-vocalized | dicta_renikud | אֲנִי רוֹצֶה לָלֶכֶת הַבַּיְתָה. | – |
| s04-vocalized | dicta_renikud_keep_dicta | אֲנִי רוֹצֶה לָלֶכֶת הַבַּיְתָה. | – |
| s04-vocalized | dicta_renikud_stress | אֲנִי רוֹצֶה לָלֶ֫כֶת הַבַּ֫יְתָה. | – |
| s05-plain | gemini_raw | אני רוצה ללכת הביתה. | אני, רוצה, ללכת, הביתה |
| s05-plain | dicta | אֲנִי רוֹצָה לָלֶכֶת הַבַּיְתָה. | – |
| s05-plain | renikud | אַנִי רוֹצַה לַלֶכֶת הַבַּיְתַה. | – |
| s05-plain | dicta_renikud | אֲנִי רוֹצָה לָלֶכֶת הַבַּיְתָה. | – |
| s05-plain | dicta_renikud_keep_dicta | אֲנִי רוֹצָה לָלֶכֶת הַבַּיְתָה. | – |
| s05-plain | dicta_renikud_stress | אֲנִי רוֹצָה לָלֶ֫כֶת הַבַּ֫יְתָה. | – |
| s05-vocalized | gemini_raw | אני רוֹצָה ללכת הביתה. | אני, ללכת, הביתה |
| s05-vocalized | dicta | אֲנִי רוֹצָה לָלֶכֶת הַבַּיְתָה. | – |
| s05-vocalized | renikud | אַנִי רוֹצָה לַלֶכֶת הַבַּיְתַה. | – |
| s05-vocalized | dicta_renikud | אֲנִי רוֹצָה לָלֶכֶת הַבַּיְתָה. | – |
| s05-vocalized | dicta_renikud_keep_dicta | אֲנִי רוֹצָה לָלֶכֶת הַבַּיְתָה. | – |
| s05-vocalized | dicta_renikud_stress | אֲנִי רוֹצָה לָלֶ֫כֶת הַבַּ֫יְתָה. | – |
| s06-plain | gemini_raw | יש לי 2 ילדים ו-2 ילדות. | (not aligned with gold) |
| s06-plain | dicta | יֵשׁ לִי שְׁנֵי יְלָדִים וּשְׁתֵּי יְלָדוֹת. | – |
| s06-plain | renikud | יֶשׁ לִי שְׁנֶי יֶלַדִים וֶשְׁתֶי יֶלַדוֹת. | – |
| s06-plain | dicta_renikud | יֵשׁ לִי שְׁנֵי יְלָדִים וֶשְׁתֶי יְלָדוֹת. | – |
| s06-plain | dicta_renikud_keep_dicta | יֵשׁ לִי שְׁנֵי יְלָדִים וּשְׁתֵּי יְלָדוֹת. | – |
| s06-plain | dicta_renikud_stress | יֵשׁ לִי שְׁנֵי יְלָדִים וֶשְׁתֶי יְלָדוֹת. | – |
| s06-vocalized | gemini_raw | יֵשׁ לִי 2 יְלָדִים וּ-2 יְלָדוֹת. | (not aligned with gold) |
| s06-vocalized | dicta | יֵשׁ לִי שְׁנֵי יְלָדִים וּשְׁתֵּי יְלָדוֹת. | – |
| s06-vocalized | renikud | יֵשׁ לִי שְׁנֶי יְלָדִים וּשְׁתֶי יְלָדוֹת. | – |
| s06-vocalized | dicta_renikud | יֵשׁ לִי שְׁנֵי יְלָדִים וּשְׁתֶי יְלָדוֹת. | – |
| s06-vocalized | dicta_renikud_keep_dicta | יֵשׁ לִי שְׁנֵי יְלָדִים וּשְׁתֵּי יְלָדוֹת. | – |
| s06-vocalized | dicta_renikud_stress | יֵשׁ לִי שְׁנֵי יְלָדִים וּשְׁתֶי יְלָדוֹת. | – |
| s07-plain | gemini_raw | מנכ״ל החברה נפגש עם הרמטכ״ל. | (not aligned with gold) |
| s07-plain | dicta | מַנְכַּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s07-plain | renikud | מַנְכַּ״ל הַחֶבְרַה נִפְגַשׁ עִם הַרַמַטְכַּ״ל. | (not aligned with gold) |
| s07-plain | dicta_renikud | מַנְכַּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s07-plain | dicta_renikud_keep_dicta | מַנְכַּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s07-plain | dicta_renikud_stress | מַנְכַּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s07-vocalized | gemini_raw | מַנְכָּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s07-vocalized | dicta | מַנְכָּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s07-vocalized | renikud | מַנְכָּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s07-vocalized | dicta_renikud | מַנְכָּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s07-vocalized | dicta_renikud_keep_dicta | מַנְכָּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s07-vocalized | dicta_renikud_stress | מַנְכָּ״ל הַחֶבְרָה נִפְגַּשׁ עִם הָרַמַטְכָּ״ל. | (not aligned with gold) |
| s08-plain | gemini_raw | הפגישה תתקיים ב-07/12/2026 בשעה 14:30. | (not aligned with gold) |
| s08-plain | dicta | הַפְּגִישָׁה תִּתְקַיֵּים בְּשִׁבְעָה בְּדֵצֶמְבֶּר אַלְפַּיִים עֶשְׂרִים וָשֵׁשׁ בְּשָׁעָה אַרְבַּע עֶשְׂרֵה וָחֵצִי. | – |
| s08-plain | renikud | הַפְּגִישַׁה תִתְקַיֶים בֶּשִׁבְעַה בֶּדֶצֶמְבֶּר אַלְפַּיִים עֶשְׂרִים וֶשֶׁשׁ בֶּשַׁעַה אַרְבַּע עֶשְׂרֶה וַחֶצִי. | – |
| s08-plain | dicta_renikud | הַפְּגִישָׁה תִּתְקַיֵּים בְּשִׁבְעָה בְּדֵצֶמְבֶּר אַלְפַּיִים עֶשְׂרִים וֶשֶׁשׁ בְּשָׁעָה אַרְבַּע עֶשְׂרֵה וָחֵצִי. | – |
| s08-plain | dicta_renikud_keep_dicta | הַפְּגִישָׁה תִּתְקַיֵּים בְּשִׁבְעָה בְּדֵצֶמְבֶּר אַלְפַּיִים עֶשְׂרִים וָשֵׁשׁ בְּשָׁעָה אַרְבַּע עֶשְׂרֵה וָחֵצִי. | – |
| s08-plain | dicta_renikud_stress | הַפְּגִישָׁה תִּתְקַיֵּים בְּשִׁבְעָה בְּדֵצֶ֫מְבֶּר אַלְפַּ֫יִים עֶשְׂרִים וֶשֶׁשׁ בְּשָׁעָה אַרְבַּע עֶשְׂרֵה וָחֵ֫צִי. | – |
| s08-vocalized | gemini_raw | הַפְּגִישָׁה תִּתְקַיֵּים בְּ-07/12/2026 בְּשָׁעָה 14:30. | (not aligned with gold) |
| s08-vocalized | dicta | הַפְּגִישָׁה תִּתְקַיֵּים בְּשִׁבְעָה בְּדֵצֶמְבֶּר אַלְפַּיִים עֶשְׂרִים וָשֵׁשׁ בְּשָׁעָה אַרְבַּע עֶשְׂרֵה וָחֵצִי. | – |
| s08-vocalized | renikud | הַפְּגִישָׁה תִּתְקַיֵּים בְּשִׁבְעַה בֶּדֶצֶמְבֶּר אַלְפַּיִים עֶשְׂרִים וֶשֶׁשׁ בְּשָׁעָה אַרְבַּע עֶשְׂרֶה וַחֶצִי. | – |
| s08-vocalized | dicta_renikud | הַפְּגִישָׁה תִּתְקַיֵּים בְּשִׁבְעָה בְּדֵצֶמְבֶּר אַלְפַּיִים עֶשְׂרִים וֶשֶׁשׁ בְּשָׁעָה אַרְבַּע עֶשְׂרֵה וָחֵצִי. | – |
| s08-vocalized | dicta_renikud_keep_dicta | הַפְּגִישָׁה תִּתְקַיֵּים בְּשִׁבְעָה בְּדֵצֶמְבֶּר אַלְפַּיִים עֶשְׂרִים וָשֵׁשׁ בְּשָׁעָה אַרְבַּע עֶשְׂרֵה וָחֵצִי. | – |
| s08-vocalized | dicta_renikud_stress | הַפְּגִישָׁה תִּתְקַיֵּים בְּשִׁבְעָה בְּדֵצֶ֫מְבֶּר אַלְפַּ֫יִים עֶשְׂרִים וֶשֶׁשׁ בְּשָׁעָה אַרְבַּע עֶשְׂרֵה וָחֵ֫צִי. | – |
| s09-plain | gemini_raw | תפתח את Google Maps. | תפתח, את |
| s09-plain | dicta | תִּפְתַּח אֶת Google Maps. | – |
| s09-plain | renikud | תִפְתַח אֶת Google Maps. | – |
| s09-plain | dicta_renikud | תִּפְתַּח אֶת Google Maps. | – |
| s09-plain | dicta_renikud_keep_dicta | תִּפְתַּח אֶת Google Maps. | – |
| s09-plain | dicta_renikud_stress | תִּפְתַּח אֶת Google Maps. | – |
| s09-vocalized | gemini_raw | תִּפְתַּח אֶת Google Maps. | – |
| s09-vocalized | dicta | תִּפְתַּח אֶת Google Maps. | – |
| s09-vocalized | renikud | תִּפְתַּח אֶת Google Maps. | – |
| s09-vocalized | dicta_renikud | תִּפְתַּח אֶת Google Maps. | – |
| s09-vocalized | dicta_renikud_keep_dicta | תִּפְתַּח אֶת Google Maps. | – |
| s09-vocalized | dicta_renikud_stress | תִּפְתַּח אֶת Google Maps. | – |
| s10-plain | gemini_raw | בוקר טוב. | בוקר, טוב |
| s10-plain | dicta | בּוֹקֶר טוֹב. | – |
| s10-plain | renikud | בּוֹקֶר טוֹב. | – |
| s10-plain | dicta_renikud | בּוֹקֶר טוֹב. | – |
| s10-plain | dicta_renikud_keep_dicta | בּוֹקֶר טוֹב. | – |
| s10-plain | dicta_renikud_stress | בּ֫וֹקֶר טוֹב. | – |
| s10-vocalized | gemini_raw | בֹּקֶר טוֹב. | – |
| s10-vocalized | dicta | בֹּקֶר טוֹב. | – |
| s10-vocalized | renikud | בֹּקֶר טוֹב. | – |
| s10-vocalized | dicta_renikud | בֹּקֶר טוֹב. | – |
| s10-vocalized | dicta_renikud_keep_dicta | בֹּקֶר טוֹב. | – |
| s10-vocalized | dicta_renikud_stress | בֹּקֶר טוֹב. | – |

## Dicta / RenikudPlus conflicts

| case | condition | word | Dicta | RenikudPlus (IPA) | used |
|---|---|---|---|---|---|
| s01-plain | dicta_renikud | הספר | הַסֵּפֶר | הַסַפַּר (hasapˈaʁ) | renikud |
| s01-plain | dicta_renikud_keep_dicta | הספר | הַסֵּפֶר | הַסַפַּר (hasapˈaʁ) | dicta |
| s01-plain | dicta_renikud_stress | הספר | הַסֵּפֶר | הַסַפַּר (hasapˈaʁ) | renikud |
| s02-plain | dicta_renikud | הספר | הַסֵּפֶר | הַסַפַּר (hasapˈaʁ) | renikud |
| s02-plain | dicta_renikud | ספר | סָפֵּר | סַפַר (safˈaʁ) | renikud |
| s02-plain | dicta_renikud_keep_dicta | הספר | הַסֵּפֶר | הַסַפַּר (hasapˈaʁ) | dicta |
| s02-plain | dicta_renikud_keep_dicta | ספר | סָפֵּר | סַפַר (safˈaʁ) | dicta |
| s02-plain | dicta_renikud_stress | הספר | הַסֵּפֶר | הַסַפַּר (hasapˈaʁ) | renikud |
| s02-plain | dicta_renikud_stress | ספר | סָפֵּר | סַפַר (safˈaʁ) | renikud |
| s03-plain | dicta_renikud | הספר | הַסֵּפֶר | הַסַפַּר (hasapˈaʁ) | renikud |
| s03-plain | dicta_renikud_keep_dicta | הספר | הַסֵּפֶר | הַסַפַּר (hasapˈaʁ) | dicta |
| s03-plain | dicta_renikud_stress | הספר | הַסֵּפֶר | הַסַפַּר (hasapˈaʁ) | renikud |
| s04-plain | dicta_renikud | רוצה | רוֹצָה | רוֹצֶה (ʁotsˈe) | renikud |
| s04-plain | dicta_renikud_keep_dicta | רוצה | רוֹצָה | רוֹצֶה (ʁotsˈe) | dicta |
| s04-plain | dicta_renikud_stress | רוצה | רוֹצָה | רוֹצֶה (ʁotsˈe) | renikud |
| s04-vocalized | dicta_renikud | רוצה | רוֹצָה | רוֹצֶה (ʁotsˈe) | renikud |
| s04-vocalized | dicta_renikud_keep_dicta | רוצה | רוֹצָה | רוֹצֶה (ʁotsˈe) | dicta |
| s04-vocalized | dicta_renikud_stress | רוצה | רוֹצָה | רוֹצֶה (ʁotsˈe) | renikud |
| s05-vocalized | dicta_renikud | רוצה | רוֹצָה | רוֹצֶה (ʁotsˈe) | renikud |
| s05-vocalized | dicta_renikud_keep_dicta | רוצה | רוֹצָה | רוֹצֶה (ʁotsˈe) | dicta |
| s05-vocalized | dicta_renikud_stress | רוצה | רוֹצָה | רוֹצֶה (ʁotsˈe) | renikud |
| s06-plain | dicta_renikud | ושתי | וּשְׁתֵּי | וֶשְׁתֶי (veʃtˈej) | renikud |
| s06-plain | dicta_renikud_keep_dicta | ושתי | וּשְׁתֵּי | וֶשְׁתֶי (veʃtˈej) | dicta |
| s06-plain | dicta_renikud_stress | ושתי | וּשְׁתֵּי | וֶשְׁתֶי (veʃtˈej) | renikud |
| s06-vocalized | dicta_renikud | ושתי | וּשְׁתֵּי | וֶשְׁתֶי (veʃtˈej) | renikud |
| s06-vocalized | dicta_renikud_keep_dicta | ושתי | וּשְׁתֵּי | וֶשְׁתֶי (veʃtˈej) | dicta |
| s06-vocalized | dicta_renikud_stress | ושתי | וּשְׁתֵּי | וֶשְׁתֶי (veʃtˈej) | renikud |
| s08-plain | dicta_renikud | ושש | וָשֵׁשׁ | וֶשֶׁשׁ (veʃˈeʃ) | renikud |
| s08-plain | dicta_renikud_keep_dicta | ושש | וָשֵׁשׁ | וֶשֶׁשׁ (veʃˈeʃ) | dicta |
| s08-plain | dicta_renikud_stress | ושש | וָשֵׁשׁ | וֶשֶׁשׁ (veʃˈeʃ) | renikud |
| s08-vocalized | dicta_renikud | ושש | וָשֵׁשׁ | וֶשֶׁשׁ (veʃˈeʃ) | renikud |
| s08-vocalized | dicta_renikud_keep_dicta | ושש | וָשֵׁשׁ | וֶשֶׁשׁ (veʃˈeʃ) | dicta |
| s08-vocalized | dicta_renikud_stress | ושש | וָשֵׁשׁ | וֶשֶׁשׁ (veʃˈeʃ) | renikud |
