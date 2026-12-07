# Hebrew TTS preprocessing (text)

39 cases from `eval_data/tts_prep/cases.jsonl`. Reading accuracy: target words (homographs, stress pairs, names) with the gold vowels; a target without nikud counts as wrong. Latency includes LLM cache hits (0 s) on reruns. Cost per answer: list prices from configs/app.yaml (LLM tokens; ElevenLabs characters, nikud included).

| condition | reading accuracy | normalization | letters kept | fallbacks | nikud coverage | mean s | LLM calls (cached) | tokens | chars | LLM $/answer | ElevenLabs $/answer |
|---|---|---|---|---|---|---|---|---|---|---|---|
| unprocessed | 0% (26) | 13% | 100% | 0 | 0% | 0.00 | 0 (0) | 0 | 21 | $0.00000 | $0.00209 |
| normalized | 0% (26) | 93% | 100% | 0 | 2% | 0.39 | 0 (0) | 0 | 24 | $0.00000 | $0.00243 |
| selective | 81% (26) | 93% | 100% | 0 | 93% | 0.92 | 39 (0) | 19454 | 38 | – | $0.00378 |
| full | 81% (26) | 93% | 100% | 0 | 99% | 0.90 | 39 (0) | 18070 | 39 | – | $0.00389 |
| local | 85% (26) | 93% | 100% | 0 | 99% | 0.47 | 0 (0) | 0 | 39 | $0.00000 | $0.00391 |
| source_aware_selective | 85% (26) | 93% | 100% | 0 | 92% | 0.97 | 39 (0) | 20949 | 37 | – | $0.00371 |
| source_aware_full | 88% (26) | 93% | 100% | 0 | 99% | 0.89 | 39 (0) | 19620 | 39 | – | $0.00389 |

## Target words

| case | condition | spoken | wrong |
|---|---|---|---|
| hom-barber | normalized | הספר קרא ספר. | הספר, קרא, ספר |
| hom-barber | selective | הַסֵּפֶר קָרָא סֵפֶר. | הספר |
| hom-barber | full | הַסֵּפֶר קָרָא סֵפֶר. | הספר |
| hom-barber | local | הַסֵּפֶר קָרָא סֵפֶר. | הספר |
| hom-barber | source_aware_selective | הַסַּפָּר קָרָא סֵפֶר. | – |
| hom-barber | source_aware_full | הַסַּפָּר קָרָא סֵפֶר. | – |
| hom-book | normalized | הספר על השולחן. | הספר |
| hom-book | selective | הַסֵּפֶר עַל הַשּׁוּלְחָן. | – |
| hom-book | full | הַסֵּפֶר עַל הַשּׁוּלְחָן. | – |
| hom-book | local | הַסֵּפֶר עַל הַשּׁוּלְחָן. | – |
| hom-book | source_aware_selective | הַסֵּפֶר עַל הַשּׁוּלְחָן. | – |
| hom-book | source_aware_full | הַסֵּפֶר עַל הַשּׁוּלְחָן. | – |
| hom-told | normalized | הוא סיפר לאמא שלו סיפור. | סיפר |
| hom-told | selective | הוּא סִיפֵּר לְאִמָּא שֶׁלּוֹ סִיפּוּר. | – |
| hom-told | full | הוּא סִיפֵּר לְאִמָּא שֶׁלּוֹ סִיפּוּר. | – |
| hom-told | local | הוּא סִיפֵּר לְאִמָּא שֶׁלּוֹ סִיפּוּר. | – |
| hom-told | source_aware_selective | הוּא סִיפֵּר לְאִמָּא שֶׁלּוֹ סִיפּוּר. | – |
| hom-told | source_aware_full | הוּא סִיפֵּר לְאִמָּא שֶׁלּוֹ סִיפּוּר. | – |
| hom-counted | normalized | היא ספרה את הכסף. | ספרה |
| hom-counted | selective | הִיא סָפְרָה אֶת הַכֶּסֶף. | – |
| hom-counted | full | הִיא סָפְרָה אֶת הַכֶּסֶף. | – |
| hom-counted | local | הִיא סָפְרָה אֶת הַכֶּסֶף. | – |
| hom-counted | source_aware_selective | הִיא סָפְרָה אֶת הַכֶּסֶף. | – |
| hom-counted | source_aware_full | הִיא סָפְרָה אֶת הַכֶּסֶף. | – |
| hom-milk | normalized | החלב במקרר. | החלב |
| hom-milk | selective | הַחָלָב בַּמְּקָרֵר. | החלב |
| hom-milk | full | הַחָלָב בַּמְּקָרֵר. | החלב |
| hom-milk | local | הֶחָלָב בַּמְּקָרֵר. | – |
| hom-milk | source_aware_selective | הַחָלָב בַּמְקָרֵר. | החלב |
| hom-milk | source_aware_full | הַחָלָב בַּמְּקָרֵר. | החלב |
| hom-fat | normalized | הורידו את החלב מהבשר. | החלב |
| hom-fat | selective | הוֹרִידוּ אֶת הַחָלָב מֵהַבָּשָׂר. | החלב |
| hom-fat | full | הוֹרִידוּ אֶת הֶחָלָב מֵהַבָּשָׂר. | החלב |
| hom-fat | local | הוֹרִידוּ אֶת הֶחָלָב מֵהַבָּשָׂר. | החלב |
| hom-fat | source_aware_selective | הוֹרִידוּ אֶת הֶחָלָב מֵהַבָּשָׂר. | החלב |
| hom-fat | source_aware_full | הוֹרִידוּ אֶת הַחֵלֶב מֵהַבָּשָׂר. | – |
| hom-oil | normalized | הוסיפו שמן למחבת. | שמן |
| hom-oil | selective | הוֹסִיפוּ שֶׁמֶן לַמַּחֲבַת. | – |
| hom-oil | full | הוֹסִיפוּ שֶׁמֶן לַמַּחֲבַת. | – |
| hom-oil | local | הוֹסִיפוּ שֶׁמֶן לַמַּחֲבַת. | – |
| hom-oil | source_aware_selective | הוֹסִיפוּ שֶׁמֶן לַמַּחֲבַת. | – |
| hom-oil | source_aware_full | הוֹסִיפוּ שֶׁמֶן לַמַּחֲבַת. | – |
| hom-fat-cat | normalized | החתול שמן. | שמן |
| hom-fat-cat | selective | הַחָתוּל שָׁמֵן. | – |
| hom-fat-cat | full | הַחָתוּל שָׁמֵן. | – |
| hom-fat-cat | local | הֶחָתוּל שָׁמֵן. | – |
| hom-fat-cat | source_aware_selective | הַחָתוּל שָׁמֵן. | – |
| hom-fat-cat | source_aware_full | הַחָתוּל שָׁמֵן. | – |
| hom-eats | normalized | הוא אוכל לחם כל בוקר. | אוכל |
| hom-eats | selective | הוּא אוֹכֵל לֶחֶם כָּל בּוֹקֶר. | – |
| hom-eats | full | הוּא אוֹכֵל לֶחֶם כָּל בּוֹקֶר. | – |
| hom-eats | local | הוּא אוֹכֵל לֶחֶם כׇּל בּוֹקֶר. | – |
| hom-eats | source_aware_selective | הוּא אוֹכֵל לֶחֶם כָּל בּוֹקֶר. | – |
| hom-eats | source_aware_full | הוּא אוֹכֵל לֶחֶם כָּל בּוֹקֶר. | – |
| hom-food | normalized | האוכל מוכן. | האוכל |
| hom-food | selective | הָאוֹכֶל מוּכָן. | – |
| hom-food | full | הָאוֹכֶל מוּכָן. | – |
| hom-food | local | הָאוֹכֶל מוּכָן. | – |
| hom-food | source_aware_selective | הָאוֹכֶל מוּכָן. | – |
| hom-food | source_aware_full | הָאוֹכֶל מוּכָן. | – |
| hom-can | normalized | אני אוכל לבוא מחר. | אוכל |
| hom-can | selective | אֲנִי אוּכַל לָבוֹא מָחָר. | – |
| hom-can | full | אֲנִי אוּכַל לָבוֹא מָחָר. | – |
| hom-can | local | אֲנִי אוּכַל לָבוֹא מָחָר. | – |
| hom-can | source_aware_selective | אֲנִי אוּכַל לָבוֹא מָחָר. | – |
| hom-can | source_aware_full | אֲנִי אוּכַל לָבוֹא מָחָר. | – |
| hom-speaks | normalized | הרופא מדבר עם המטופל. | מדבר |
| hom-speaks | selective | הָרוֹפֵא מְדַבֵּר עִם הַמְּטוּפָל. | – |
| hom-speaks | full | הָרוֹפֵא מְדַבֵּר עִם הַמְּטוּפָל. | – |
| hom-speaks | local | הָרוֹפֵא מְדַבֵּר עִם הַמְּטוּפָּל. | – |
| hom-speaks | source_aware_selective | הָרוֹפֵא מְדַבֵּר עִם הַמְּטוּפָּל. | – |
| hom-speaks | source_aware_full | הָרוֹפֵא מְדַבֵּר עִם הַמְּטוּפָּל. | – |
| hom-desert | normalized | המדבר חם מאוד בקיץ. | המדבר |
| hom-desert | selective | הַמִּדְבָּר חַם מְאוֹד בַּקַּיִץ. | – |
| hom-desert | full | הַמִּדְבָּר חַם מְאוֹד בַּקַּיִץ. | – |
| hom-desert | local | הַמִּדְבָּר חַם מְאוֹד בַּקַּיִץ. | – |
| hom-desert | source_aware_selective | הַמִּדְבָּר חַם מְאוֹד בַּקַּיִץ. | – |
| hom-desert | source_aware_full | הַמִּדְבָּר חַם מְאוֹד בַּקַּיִץ. | – |
| hom-passed | normalized | הוא עבר את המבחן. | עבר |
| hom-passed | selective | הוּא עָבַר אֶת הַמִּבְחָן. | – |
| hom-passed | full | הוּא עָבַר אֶת הַמִּבְחָן. | – |
| hom-passed | local | הוּא עָבַר אֶת הַמִּבְחָן. | – |
| hom-passed | source_aware_selective | הוּא עָבַר אֶת הַמִּבְחָן. | – |
| hom-passed | source_aware_full | הוּא עָבַר אֶת הַמִּבְחָן. | – |
| hom-past | normalized | אנחנו לומדים על העבר. | העבר |
| hom-past | selective | אנחנו לומדים עַל הֶעָבָר. | – |
| hom-past | full | אֲנַחְנוּ לוֹמְדִים עַל הֶעָבָר. | – |
| hom-past | local | אֲנַחְנוּ לוֹמְדִים עַל הֶעָבָר. | – |
| hom-past | source_aware_selective | אֲנַחְנוּ לוֹמְדִים עַל הֶעָבָר. | – |
| hom-past | source_aware_full | אֲנַחְנוּ לוֹמְדִים עַל הֶעָבָר. | – |
| ent-kishon | normalized | אפרים קישון כתב הרבה ספרים. | אפרים, קישון, ספרים |
| ent-kishon | selective | אֶפְרַיִם קִישׁוֹן כָּתַב הַרְבֵּה סְפָרִים. | – |
| ent-kishon | full | אֶפְרַיִם קִישׁוֹן כָּתַב הַרְבֵּה סְפָרִים. | – |
| ent-kishon | local | אֶפְרַיִם קִישׁוֹן כָּתַב הַרְבֵּה סְפָרִים. | – |
| ent-kishon | source_aware_selective | אֶפְרַיִם קִישׁוֹן כָּתַב הַרְבֵּה סְפָרִים. | – |
| ent-kishon | source_aware_full | אֶפְרַיִם קִישׁוֹן כָּתַב הַרְבֵּה סְפָרִים. | – |
| ent-haifa | normalized | המרפאה נמצאת בחיפה. | בחיפה |
| ent-haifa | selective | המרפאה נמצאת בְּחֵיפָה. | – |
| ent-haifa | full | הַמִּרְפָּאָה נִמְצֵאת בְּחֵיפָה. | – |
| ent-haifa | local | הַמִּרְפָּאָה נִמְצֵאת בְּחֵיפָה. | – |
| ent-haifa | source_aware_selective | הַמִּרְפָּאָה נִמְצֵאת בְּחֵיפָה. | – |
| ent-haifa | source_aware_full | הַמִּרְפָּאָה נִמְצֵאת בְּחֵיפָה. | – |
| ent-hadassah | normalized | דוקטור ג'ונתן מילר עובד בהדסה. | בהדסה |
| ent-hadassah | selective | דוקטור ג'וֹנָתָן מִילֶר עוֹבֵד בְּהַדָּסָה. | בהדסה |
| ent-hadassah | full | דּוֹקְטוֹר ג'וֹנָתָן מִילֶר עוֹבֵד בְּהַדָּסָה. | בהדסה |
| ent-hadassah | local | דּוֹקְטוֹר ג'וֹנָתָן מִילֶר עוֹבֵד בַּהֲדַסָּה. | – |
| ent-hadassah | source_aware_selective | דוקטור ג'ונתן מילר עוֹבֵד בְּהַדָּסָה. | בהדסה |
| ent-hadassah | source_aware_full | דּוֹקְטוֹר ג'וֹנָתָן מִילֶר עוֹבֵד בְּהֲדַסָּה. | בהדסה |
| stress-cowboy | normalized | הבוקר רכב על סוס. | הבוקר |
| stress-cowboy | selective | הַבּוֹקֶר רָכַב עַל סוּס. | הבוקר |
| stress-cowboy | full | הַבּוֹקֶר רָכַב עַל סוּס. | הבוקר |
| stress-cowboy | local | הַבּוֹקֶר רָכַב עַל סוּס. | הבוקר |
| stress-cowboy | source_aware_selective | הַבּוֹקֶר רָכַב עַל סוּס. | הבוקר |
| stress-cowboy | source_aware_full | הַבּוֹקֶר רָכַב עַל סוּס. | הבוקר |
| stress-morning | normalized | אני שותה קפה כל בוקר. | בוקר |
| stress-morning | selective | אֲנִי שׁוֹתֶה קָפֶה כָּל בּוֹקֶר. | – |
| stress-morning | full | אֲנִי שׁוֹתֶה קָפֶה כָּל בּוֹקֶר. | – |
| stress-morning | local | אֲנִי שׁוֹתֶה קָפֶה כׇּל בּוֹקֶר. | – |
| stress-morning | source_aware_selective | אֲנִי שׁוֹתֶה קָפֶה כָּל בּוֹקֶר. | – |
| stress-morning | source_aware_full | אֲנִי שׁוֹתֶה קָפֶה כָּל בּוֹקֶר. | – |
| stress-porter | normalized | הסבל סחב את התיקים. | הסבל |
| stress-porter | selective | הַסַּבָּל סָחַב אֶת הַתִּיקִים. | – |
| stress-porter | full | הַסַּבָּל סָחַב אֶת הַתִּיקִים. | – |
| stress-porter | local | הַסֵּבֶל סָחַב אֶת הַתִּיקִים. | הסבל |
| stress-porter | source_aware_selective | הַסַּבָּל סָחַב אֶת הַתִּיקִים. | – |
| stress-porter | source_aware_full | הַסַּבָּל סָחַב אֶת הַתִּיקִים. | – |
| stress-suffering | normalized | התרופה מפחיתה את הסבל. | הסבל |
| stress-suffering | selective | הַתְּרוּפָה מַפְחִיתָה אֶת הַסֵּבֶל. | – |
| stress-suffering | full | הַתְּרוּפָה מַפְחִיתָה אֶת הַסֵּבֶל. | – |
| stress-suffering | local | הַתְּרוּפָה מַפְחִיתָה אֶת הַסֵּבֶל. | – |
| stress-suffering | source_aware_selective | הַתְּרוּפָה מַפְחִיתָה אֶת הַסֵּבֶל. | – |
| stress-suffering | source_aware_full | הַתְּרוּפָה מַפְחִיתָה אֶת הַסֵּבֶל. | – |

## Normalization misses

- num-decimal-litre (normalized): שתו אחת נקודה חמש ליטר מים ביום.
- num-decimal-litre (selective): שתו אחת נקודה חמש ליטר מים ביום.
- num-decimal-litre (full): שתו אחת נקודה חמש ליטר מים ביום.
- num-decimal-litre (local): שתו אחת נקודה חמש ליטר מים ביום.
- num-decimal-litre (source_aware_selective): שתו אחת נקודה חמש ליטר מים ביום.
- num-decimal-litre (source_aware_full): שתו אחת נקודה חמש ליטר מים ביום.
