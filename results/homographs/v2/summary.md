# Homograph readings `v2`

- 111 sentences (eval_data/homographs/cases.jsonl): 64 dev, 15 morph, 32 test; 6 without an English source
- backend `dicta_renikud` (full nikud), dictionary `configs/hebrew/homographs.yaml`
- dev cases were written with the dictionary; test cases afterwards, not used to tune it

| condition | dev | morph | test | all | broken by the dictionary |
| --- | --- | --- | --- | --- | --- |
| backend | 57/69 (83%) | 16/20 (80%) | 34/41 (83%) | 107/130 (82%) | 0 |
| dictionary_he | 59/69 (86%) | 17/20 (85%) | 38/41 (93%) | 114/130 (88%) | 0 |
| dictionary | 69/69 (100%) | 20/20 (100%) | 41/41 (100%) | 130/130 (100%) | 0 |
| dictionary_he_morph | 60/69 (87%) | 17/20 (85%) | 38/41 (93%) | 115/130 (88%) | 0 |
| dictionary_morph | 69/69 (100%) | 20/20 (100%) | 41/41 (100%) | 130/130 (100%) | 0 |

Changes the dictionary made (dictionary_morph, the app), by evidence: source 16, grammar 5, context 2

## Wrong readings

| case | split | condition | word | spoken | gold |
| --- | --- | --- | --- | --- | --- |
| he-barber | dev | backend | ספר | סַפַר | סַפָּר |
| he-barber | dev | dictionary_he | ספר | סַפַר | סַפָּר |
| he-barber | dev | dictionary_he_morph | ספר | סַפַר | סַפָּר |
| my-barber | dev | backend | הספר | הַסֵּפֶר | הַסַּפָּר |
| my-barber | dev | dictionary_he | הספר | הַסֵּפֶר | הַסַּפָּר |
| my-barber | dev | dictionary_he_morph | הספר | הַסֵּפֶר | הַסַּפָּר |
| milk-fridge | dev | backend | החלב | הַחָלָב | הֶחָלָב |
| milk-fridge | dev | dictionary_he | החלב | הַחָלָב | הֶחָלָב |
| milk-fridge | dev | dictionary_he_morph | החלב | הַחָלָב | הֶחָלָב |
| fat-fridge | dev | backend | החלב | הַחָלָב | הַחֵלֶב |
| fat-fridge | dev | dictionary_he | החלב | הַחָלָב | הַחֵלֶב |
| fat-fridge | dev | dictionary_he_morph | החלב | הַחָלָב | הַחֵלֶב |
| avoid-fat | dev | backend | מחלב | מֵחָלָב | מֵחֵלֶב |
| avoid-fat | dev | dictionary_he | מחלב | מֵחָלָב | מֵחֵלֶב |
| avoid-fat | dev | dictionary_he_morph | מחלב | מֵחָלָב | מֵחֵלֶב |
| the-mother | dev | backend | האם | הַאִם | הָאֵם |
| the-mother | dev | dictionary_he | האם | הַאִם | הָאֵם |
| the-mother | dev | dictionary_he_morph | האם | הַאִם | הָאֵם |
| reigned | dev | backend | מלך | מֶלֶך | מָלַךְ |
| reigned | dev | dictionary_he | מלך | מֶלֶך | מָלַךְ |
| reigned | dev | dictionary_he_morph | מלך | מֶלֶך | מָלַךְ |
| guaranteed | dev | backend | ערב | עַרֶב | עָרַב |
| guaranteed | dev | dictionary_he | ערב | עַרֶב | עָרַב |
| chest-pain | dev | backend | בחזה | בַּחַזֶה | בֶּחָזֶה |
| porter | dev | backend | הסבל | הַסַבַל | הַסַּבָּל |
| porter | dev | dictionary_he | הסבל | הַסַבַל | הַסַּבָּל |
| porter | dev | dictionary_he_morph | הסבל | הַסַבַל | הַסַּבָּל |
| brown | dev | backend | חום | חוֹם | חוּם |
| brown | dev | dictionary_he | חום | חוֹם | חוּם |
| brown | dev | dictionary_he_morph | חום | חוֹם | חוּם |
| his-past | dev | backend | העבר | הַעַבַר | הֶעָבָר |
| t-book-from-barber | test | backend | מהספר | מֶהַסֶפַר | מֵהַסַּפָּר |
| t-book-from-barber | test | dictionary_he | מהספר | מֶהַסֶפַר | מֵהַסַּפָּר |
| t-book-from-barber | test | dictionary_he_morph | מהספר | מֶהַסֶפַר | מֵהַסַּפָּר |
| t-trim-fat | test | backend | החלב | הַחַלַב | הַחֵלֶב |
| t-trim-fat | test | dictionary_he | החלב | הַחַלַב | הַחֵלֶב |
| t-trim-fat | test | dictionary_he_morph | החלב | הַחַלַב | הַחֵלֶב |
| t-he-fat-meat | test | backend | החלב | הַחַלַב | הַחֵלֶב |
| t-uncle-barber | test | backend | ספר | סַפַר | סַפָּר |
| t-uncle-barber | test | dictionary_he | ספר | סַפַר | סַפָּר |
| t-uncle-barber | test | dictionary_he_morph | ספר | סַפַר | סַפָּר |
| t-chest-pain-worse | test | backend | בחזה | בַּחַזֶה | בֶּחָזֶה |
| t-grandpa-past | test | backend | העבר | הַעַבַר | הֶעָבָר |
| t-he-barber-haircut | test | backend | הספר | הַסַפֶר | הַסַּפָּר |
| m-went-to-barber | morph | backend | לספר | לְסַפֵּר | לַסַּפָּר |
| m-went-to-barber | morph | dictionary_he | לספר | לְסַפֵּר | לַסַּפָּר |
| m-went-to-barber | morph | dictionary_he_morph | לספר | לְסַפֵּר | לַסַּפָּר |
| m-from-a-book | morph | backend | מספר | מִסֶפֶּר | מִסֵּפֶר |
| m-from-a-book | morph | dictionary_he | מספר | מִסֶפֶּר | מִסֵּפֶר |
| m-from-a-book | morph | dictionary_he_morph | מספר | מִסֶפֶּר | מִסֵּפֶר |
| m-from-mountains | morph | backend | מההרים | מֶהַהַרִים | מֵהֶהָרִים |
| m-talks-with-barber | morph | backend | הספר | הַסֵּפֶר | הַסַּפָּר |
| m-talks-with-barber | morph | dictionary_he | הספר | הַסֵּפֶר | הַסַּפָּר |
| m-talks-with-barber | morph | dictionary_he_morph | הספר | הַסֵּפֶר | הַסַּפָּר |

## Dictionary decisions (dictionary_morph, the app)

- barber-counted: הספר → הַסַפַּר (barber; source:barber (in order); kept)
- barber-counted: ספר → סַפַר (counted; source:counted (in order); kept)
- barber-counted: בספר → בַּסֵּפֶר (book; source:book (in order); kept)
- he-barber: ספר → סַפָּר (barber; source:barber; changed)
- he-counted: ספר → סָפַר (counted; source:counted; kept)
- my-book: הספר → הַסֵּפֶר (book; source:book; kept)
- my-barber: הספר → הַסַּפָּר (barber; source:barber; changed)
- milk-fridge: החלב → הֶחָלָב (milk; source:milk; changed)
- fat-fridge: החלב → הַחֵלֶב (animal fat; source:fat; changed)
- avoid-milk: מחלב → מֵחָלָב (milk; source:milk; kept)
- avoid-fat: מחלב → מֵחֵלֶב (animal fat; source:fat; changed)
- add-milk: חלב → חָלָב (milk; source:milk; kept)
- he-fat: שמן → שָׁמֵן (fat; source:fat; kept)
- olive-oil: שמן → שֶׁמֶן (oil; source:oil; kept)
- he-put: שם → שָׂם (puts; grammar; kept)
- he-there: שם → שָׁם (there; source:there; kept)
- your-name: השם → הַשֵּׁם (name; grammar; kept)
- the-mother: האם → הָאֵם (the mother; source:mother; changed)
- nation: עם → עַם (nation; source:nation; kept)
- with-friend: עם → עִם (with; source:with; kept)
- fought: לחם → לָחַם (fought; source:fought; kept)
- bread: לחם → לֶחֶם (bread; source:bread; kept)
- reigned: מלך → מָלַךְ (reigned; source:reigned; changed)
- king: המלך → הַמֶּלֶךְ (king; grammar; kept)
- guaranteed: ערב → עָרַב (guaranteed; source:guaranteed; changed)
- evening: בערב → בָּעֶרֶב (evening; grammar; kept)
- buried: קבר → קָבַר (buried; grammar; kept)
- old-grave: הקבר → הַקֶּבֶר (grave; grammar; kept)
- old-grave: ישן → יַשַׁן (old / slept; source:old; kept)
- baby-sleeps: ישן → יָשֵׁן (sleeping; source:sleeping; kept)
- rode: רכב → רָכַב (rode; source:rode; kept)
- vehicle: הרכב → הָרֶכֶב (vehicle; grammar; kept)
- grew-stronger: גבר → גָּבַר (grew stronger; source:stronger; kept)
- a-man: גבר → גֶּבֶר (man; source:man; kept)
- tells: מספר → מְסַפֵּר (tells; source:tells; kept)
- tells: ערב → עֶרֶב (evening; grammar; kept)
- number: המספר → הַמִּסְפָּר (number; source:number; kept)
- handwriting: הכתב → הַכְּתַב (handwriting; source:handwriting; kept)
- reporter: הכתב → הַכַּתָּב (reporter; source:reporter; kept)
- full: שבע → שַׂבֶעַ (full (after eating); source:full; kept)
- seven: שבע → שֶׁבַע (seven; source:seven; kept)
- predicted: חזה → חָזָה (predicted; source:predicted; kept)
- chest-pain: כאב → כְּאֵב (pain; source:pain; kept)
- chest-pain: בחזה → בֶּחָזֶה (chest; grammar; changed)
- suffered: סבל → סָבַל (suffered; source:suffered; kept)
- porter: הסבל → הַסַבָּל (porter; source:porter; changed)
- worked: עבד → עָבַד (worked; source:worked; kept)
- slave: העבד → הָעֶבֶד (slave; grammar; kept)
- digit: הספרה → הַסִּפְרָה (digit; grammar; kept)
- conquered: כבש → כָּבַשׁ (conquered; grammar; kept)
- lamb: הכבש → הַכֶּבֶשׂ (lamb; source:lamb; kept)
- sold: מכר → מָכַר (sold; grammar; kept)
- acquaintance: מכר → מַכַּר (acquaintance; source:acquaintance; kept)
- broke: שבר → שָׁבַר (broke; grammar; kept)
- fracture: השבר → הַשֶּׁבֶר (fracture; grammar; kept)
- fever: החום → הַחוֹם (heat / fever; source:fever; kept)
- brown: חום → חוּם (brown; source:brown; changed)
- hurt: כאב → כָּאַב (hurt; source:hurt; kept)
- pain: הכאב → הַכְּאֵב (pain; grammar; kept)
- lifted: הרים → הֵרִים (lifted; grammar; kept)
- mountains: הרים → הָרִים (mountains; source:mountains; kept)
- beyond: מעבר → מֵעֵבֶר (beyond; source:beyond; kept)
- crossing: המעבר → הַמַּעֲבָר (crossing; grammar; kept)
- his-past: העבר → הֶעָבָר (past; grammar; changed)
- remembered: זכר → זָכַר (remembered / male; grammar; kept)
- remembered: השם → הַשֵּׁם (name; grammar; kept)
- in-memory: לזכר → לְזֵכֶר (memory; source:memory; kept)
- room: החדר → הַחֶדֶר (room; grammar; kept)
- penetrated: חדר → חָדַר (penetrated; source:entered; kept)
- t-hairdresser-book: הספר → הַסַפַּר (barber; source:hairdresser (in order); kept)
- t-hairdresser-book: ספר → סֵפֶר (book; source:book (in order); kept)
- t-book-from-barber: הספר → הַסֵּפֶר (book; source:book (in order); kept)
- t-book-from-barber: מהספר → מֶהַסַפָּר (barber; source:barber (in order); changed)
- t-glass-milk: חלב → חָלָב (milk; source:milk; kept)
- t-trim-fat: החלב → הַחֵלֶב (animal fat; source:fat; changed)
- t-he-coffee-milk: חלב → חָלָב (milk; context:קפה; kept)
- t-he-fat-meat: החלב → הַחֵלֶב (animal fat; context:בשר; changed)
- t-uncle-barber: ספר → סַפָּר (barber; source:barber; changed)
- t-medicine-name: שם → שֵׁם (name; source:name; kept)
- t-if-mother: האם → הָאֵם (the mother; source:mother; kept)
- t-whole-nation: העם → הָעָם (nation; grammar; kept)
- t-fought-with: לחם → לָחַם (fought; source:fought; kept)
- t-fought-with: עם → עִם (with; source:with; kept)
- t-the-bread: הלחם → הַלֶּחֶם (bread; grammar; kept)
- t-king-ruled: המלך → הַמֶּלֶךְ (king; grammar; kept)
- t-king-ruled: מלך → מָלַךְ (reigned; source:ruled (in order); kept)
- t-every-evening: ערב → עֶרֶב (evening; grammar; kept)
- t-car-broke-down: הרכב → הָרֶכֶב (vehicle; grammar; kept)
- t-reporter-wrote: הכתב → הַכַּתָּב (reporter; source:reporter (in order); kept)
- t-reporter-wrote: כתב → כָּתַב (wrote; source:wrote (in order); kept)
- t-high-fever: חום → חוֹם (heat / fever; source:fever; kept)
- t-chest-pain-worse: הכאב → הַכְּאֵב (pain; grammar; kept)
- t-chest-pain-worse: בחזה → בֶּחָזֶה (chest; grammar; changed)
- t-broke-glass: שבר → שָׁבַר (broke; grammar; kept)
- t-xray-fracture: שבר → שֶׁבֶר (fracture; source:fracture; kept)
- t-the-meal: האוכל → הָאוֹכֶל (food; grammar; kept)
- t-crossed-desert: המדבר → הַמִּדְבָּר (desert; grammar; kept)
- t-who-speaking: מדבר → מְדַבֵּר (speaks; source:speaking; kept)
- t-number-form: המספר → הַמִּסְפָּר (number; source:number; kept)
- t-grandpa-past: מספר → מְסַפֵּר (tells; source:tells; kept)
- t-grandpa-past: העבר → הֶעָבָר (past; grammar; changed)
- t-he-put-book-shelf: שם → שָׂם (puts; grammar; kept)
- t-he-barber-haircut: הספר → הַסַפָּר (barber; context:תספורת; changed)
- t-mother-of-patient: האם → הַאֵם (the mother; source:mother; kept)
- t-lamb-meat: כבש → כֶּבֶשׂ (lamb; source:lamb; kept)
- m-tell-about-book: לספר → לְסַפֵּר (to tell; morphology:VERB; kept)
- m-tell-about-book: הספר → הַסֵּפֶר (book; source:book; kept)
- m-went-to-barber: לספר → לַסַּפָּר (to the barber; source:barber; changed)
- m-from-a-book: מספר → מִסֵּפֶר (from a book; source:from a book; changed)
- m-picked-up-book: הרים → הֵרִים (lifted; grammar; kept)
- m-picked-up-book: הספר → הַסֵּפֶר (book; source:book; kept)
- m-tell-me-book: הספר → הַסֵּפֶר (book; source:book; kept)
- m-hard-to-tell: לספר → לְסַפֵּר (to tell; grammar; kept)
- m-from-mountains: מההרים → מֶהֶהָרִים (mountains; grammar; changed)
- m-telling-children: מספר → מְסַפֵּר (tells; source:telling; kept)
- m-several-people: מספר → מִסְפַּר (number; source:several; kept)
- m-he-tell-you: לספר → לְסַפֵּר (to tell; morphology:VERB; kept)
- m-he-lifted-bag: הרים → הֵרִים (lifted; grammar; kept)
- m-and-barber-counted: והספר → וֶהַסַפַּר (barber; source:barber (in order); kept)
- m-and-barber-counted: ספר → סַפַר (counted; grammar; kept)
- m-when-book-arrived: כשהספר → כְּשֶׁהַסֵּפֶר (book; source:book; kept)
- m-talks-with-barber: מדבר → מְדַבֵּר (speaks; source:talks; kept)
- m-talks-with-barber: עם → עִם (with; source:with; kept)
- m-talks-with-barber: הספר → הַסַּפָּר (barber; source:barber; changed)
- m-to-the-desert: למדבר → לַמִּדְבָּר (desert; grammar; kept)
