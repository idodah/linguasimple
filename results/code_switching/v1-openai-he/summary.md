# Code-switching in speech `v1-openai-he`

eval_data/code_switching/cases.jsonl; Hebrew TTS `fallback`. ASR round trip: intelligibility to a recognizer, not naturalness (clips in audio/).

| Answer | ASR | Condition | TTS | Listed targets heard | target CER | Unlisted heard | target CER | Other words heard |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| en | api | as_written | elevenlabs | 8/11 (73%) | 5% | 1/3 (33%) | 6% | 164/165 (99%) |
| en | api | dictionary | elevenlabs | 8/11 (73%) | 5% | 1/3 (33%) | 34% | 165/165 (100%) |
| he | api | as_written | openai | 15/19 (79%) | 9% | 2/3 (67%) | 13% | 58/70 (83%) |
| he | api | dictionary | openai | 13/19 (68%) | 15% | 2/3 (67%) | 13% | 58/70 (83%) |

## Transcripts

| case | condition | spoken | heard (api) |
| --- | --- | --- | --- |
| he-whatsapp | as_written | שַׁלְחוּ אֶת הַתּוֹצָאוֹת בְּ-WhatsApp. | שלחו את התוצאות בוואטסאפ. |
| he-whatsapp | dictionary | שָׁלְחוּ אֶת הַתּוֹצָאוֹת בְּוַוטְסְאַפּ. | שלחו את התוצאות בוואטסאפ. |
| he-zoom | as_written | פָּתְחוּ אֶת Zoom בֶּאַיְיפוֹן. | פטרו את סום באייפון. |
| he-zoom | dictionary | פָּתְחוּ אֶת זוּם בֶּאַיְיפוֹן. | פתרו את זום באייפון. |
| he-gmail-login | as_written | הִיכָּנְסוּ לְ-Gmail וְלַחֲצוּ עַל Login. | היכנסו לג'ימייל ולחצו על לוגין. |
| he-gmail-login | dictionary | הִיכָּנְסוּ לְגִ'ימֵיְיל וְלַחֲצוּ עַל לוֹגִין. | He cansol a Gmail, venafrtsu alhav. |
| he-meeting-team | as_written | יֵשׁ לְךָ meeting עִם הָ-team בְּשָׁלוֹשׁ. | יש לפעם מיטינג עם הצוות בשלוש. |
| he-meeting-team | dictionary | יֵשׁ לְךָ מִיטִינְג עִם הַטִּים בְּשָׁלוֹשׁ. | יש לך מיטינג עם התים בשלוש. |
| he-app-store | as_written | תּוֹרִידוּ אֶת הָאַפְּלִיקַצְיָה מֵהַ-App Store. | Tuħidu, eta applikazzjoni meħa App Store. |
| he-app-store | dictionary | תּוֹרִידוּ אֶת הָאַפְּלִיקַצְיָה מֵהָאַפּ סְטוֹר. | Torido eta aplikazia meha App Store. |
| he-app | as_written | קָבְעוּ תּוֹר דֶּרֶךְ הַ-app שֶׁל מַכַּבִּי. | כבודו, תו דרך האפ של מכבי. |
| he-app | dictionary | קָבְעוּ תּוֹר דֶּרֶךְ הָאַפּ שֶׁל מַכַּבִּי. | קבעו תור דרך האפל של מכבי. |
| he-email | as_written | הָרוֹפֵא שָׁלַח לְךָ email עִם הַסִּיכּוּם. | הרופא שלח לך אימייל עם הסיכום. |
| he-email | dictionary | הָרוֹפֵא שָׁלַח לְךָ אִימֵיְיל עִם הַסִּיכּוּם. | הרופא שלח לך אימייל עם הסיכום. |
| he-update | as_written | תַּעֲשׂוּ update לָאַפְּלִיקַצְיָה לִפְנֵי הַבְּדִיקָה. | תעשו עדכט לאפליקציה. לפני הבדיקה. |
| he-update | dictionary | תַּעֲשׂוּ אַפְּדֵיְיט לַאַפְּלִיקַצְיַה לִפְנֵי הַבְּדִיקָה. | Taqsu update l-applikazzjoni, li qabel il-bdika. |
| he-link | as_written | הַ-link נִמְצָא בַּהוֹדָעָה שֶׁשָּׁלַחְנוּ. | הלינק נמצא בהודעה ששלחנו. |
| he-link | dictionary | הַלִּינְק נִמְצָא בַּהוֹדָעָה שֶׁשָּׁלַחְנוּ. | הלינק נמצא בהודעה ששלחנו. |
| he-drive | as_written | שַׁמְרוּ אֶת הַקּוֹבֶץ בְּ-Google Drive. | שמרו את הקובץ בגוגל דרייב. |
| he-drive | dictionary | שַׁמְרוּ אֶת הַקּוֹבֶץ בְּגוּגְל דְּרַיְיב. | שמרו את הקובץ בגוגל דרייב. |
| he-maps | as_written | פָּתְחוּ אֶת Google Maps וֶנֻוְוטוּ לֶמִרְפֶּאַה. | Tatou et Google Maps, venavto lemirpea. |
| he-maps | dictionary | פָּתְחוּ אֶת גּוּגְל מַפְּס וְנַוְּוטוּ לֶמִרְפַּאַה. | פתחו את גוגל מפסים ונווטו למרפאה. |
| he-wifi | as_written | הִתְחַבְּרוּ לַ-WiFi שֶׁל בֵּית הַחוֹלִים. | התחברו לוויי-פיי של בית החולים. |
| he-wifi | dictionary | הִתְחַבְּרוּ לְוַוי פַיְי שֶׁל בֵּית הַחוֹלִים. | התחברו לוויה של בית החולים. |
| he-password | as_written | הֶזִינוּ אֶת הַ-password שֶׁקִּיבַּלְתֶּם. | הזינו את ה-password שקיבלתם. |
| he-password | dictionary | הֶזִינוּ אֶת הַפָּסְוֶורְד שֶׁקִּיבַּלְתֶּם. | הזינו את הסיסמאות שקיבלתם. |
| he-feedback | as_written | תְּנוּ לָנוּ feedback עַל הַשֵּׁירוּת. | תנו לנו פידבק על השירות. |
| he-feedback | dictionary | תְּנוּ לָנוּ פִּידְבֶּק עַל הַשֵּׁירוּת. | תנו לנו פידבק על השירות. |
| he-paypal | as_written | אֶפְשָׁר לְשַׁלֵּם בְּ-Bit אוֹ בְּ-PayPal. | אפשר לשלם בביט או בפייפל. |
| he-paypal | dictionary | אֶפְשָׁר לְשַׁלֵּם בְּבִּיט אוֹ בְּפֵּיְיפָּל. | אפשר לשלם בביט או בפייפל. |
| he-teams | as_written | הַפְּגִישָׁה תִּהְיֶה בְּ-Teams מָחָר בַּבּוֹקֶר. | הפגישה תהיה בטיםס מחר בבוקר. |
| he-teams | dictionary | הַפְּגִישָׁה תִּהְיֶה בְּטִימְס מָחָר בַּבּוֹקֶר. | הפגישה תהיה בטימס, מחר בבוקר. |
| he-dropbox | as_written | הִשְׁתַּמְּשׁוּ בְּ-Dropbox כְּדֵי לְשַׁתֵּף אֶת הַקְּבָצִים. | השתמשו בדרופבוקס כדי לשתף את הקבצים. |
| he-dropbox | dictionary | הִשְׁתַּמְּשׁוּ בְּ-Dropbox כְּדֵי לְשַׁתֵּף אֶת הַקְּבָצִים. | השתמשו בדרופבוקס כדי לשתף את הקבצים. |
| he-newsletter | as_written | קַרְאוּ אֶת הַ-newsletter הַחׇודְשִׁי שֶׁלָּנוּ. | קראו את הניוזלטר החודשי שלנו. |
| he-newsletter | dictionary | קַרְאוּ אֶת הַ-newsletter הַחׇודְשִׁי שֶׁלָּנוּ. | קראו את הניוזלטר החודשי שלנו. |
| he-acamol | as_written | הַתְּרוּפָה Acamol מוֹרִידָה חוֹם. | התעופה, הכמול, מורידה חום. |
| he-acamol | dictionary | הַתְּרוּפָה Acamol מוֹרִידָה חוֹם. | התעופה, הכמול, מורידה חום. |
| en-arnona | as_written | Your arnona bill (ארנונה) is due on Sunday. | Your Arnone bill is due on Sunday. |
| en-arnona | dictionary | Your arnona bill (arnona) is due on Sunday. | Your Arnona bill, Arnona, is due on Sunday. |
| en-kupat | as_written | When you go to your appointment at קופת חולים מכבי, remember to bring your ID card and the referral letter from your doctor. | When you go to your appointment at Kupat Holim Maccabi, remember to bring your ID card and the referral letter from your doctor. |
| en-kupat | dictionary | When you go to your appointment at kupat kholim Maccabi, remember to bring your ID card and the referral letter from your doctor. | When you go to your appointment at Kupat Holim Maccabi, remember to bring your ID card and the referral letter from your doctor. |
| en-yipuy | as_written | The legal term ייפוי כוח means power of attorney, a document that lets someone you trust act on your behalf. | A legal term, yipui koach, means power of attorney, a document that lets someone you trust act on your behalf. |
| en-yipuy | dictionary | The legal term yipuy koakh means power of attorney, a document that lets someone you trust act on your behalf. | The legal term yupui koak means power of attorney, a document that lets someone you trust act on your behalf. |
| en-bituach | as_written | You should ask the ביטוח לאומי office about your מענק, and bring your bank details and a copy of your identity card with you. | You should ask the ביטוח לאומי office about your מענק, and bring your bank details and a copy of your identity card with you. |
| en-bituach | dictionary | You should ask the Bituakh Leumi office about your maanak, and bring your bank details and a copy of your identity card with you. | You should ask the Bituach Leumi office about your manak, and bring your bank details and a copy of your identity card with you. |
| en-teudat | as_written | Please bring your תעודת זהות to the appointment, because the clerk will need to check your identity before anything else. | Please bring your Teudat Zehut to the appointment, because the clerk will need to check your identity before anything else. |
| en-teudat | dictionary | Please bring your teudat zehut to the appointment, because the clerk will need to check your identity before anything else. | Please bring your teudat zehut to the appointment, because the clerk will need to check your identity before anything else. |
| en-hafnaya | as_written | You need a הפניה from your family doctor. | You need a hafnia from your family doctor. |
| en-hafnaya | dictionary | You need a hafnaya from your family doctor. | You need a hafnia from your family doctor. |
| en-tofes | as_written | Ask for a טופס before the surgery. | Ask for a toffes before the surgery. |
| en-tofes | dictionary | Ask for a tofes before the surgery. | Ask for a toffs before the surgery. |
| en-hishtatfut | as_written | Before you see the doctor, pay the השתתפות עצמית at the front desk and keep the receipt for your records. | Before you see the doctor, pay the Hishtatfut atzmit at the front desk and keep the receipt for your records. |
| en-hishtatfut | dictionary | Before you see the doctor, pay the hishtatfut atzmit at the front desk and keep the receipt for your records. | Before you see the doctor, pay the Hishtatfut atzmit at the front desk and keep the receipt for your records. |
| en-mashkanta | as_written | Your משכנתא payment changed this month. | Your Mishkanta payment changed this month. |
| en-mashkanta | dictionary | Your mashkanta payment changed this month. | Your Mash canter payment changed this month. |
| en-lishka | as_written | If you lost your job, you should visit the לשכת התעסוקה next week and register as soon as possible. | If you lost your job, you should visit the Lishkat Hatasuka next week and register as soon as possible. |
| en-lishka | dictionary | If you lost your job, you should visit the lishkat hataasuka next week and register as soon as possible. | If you lost your job, you should visit the Lishkat Hatasuka next week and register as soon as possible. |
| en-kartis | as_written | Please show your כרטיס מגנטי at the clinic reception when you arrive for the blood test tomorrow. | Please show your Cartis magneti at the clinic reception when you arrive for the blood test tomorrow. |
| en-kartis | dictionary | Please show your kartis magneti at the clinic reception when you arrive for the blood test tomorrow. | Please show your cartes magnétiques at the clinic reception when you arrive for the blood test tomorrow. |
| en-misrad | as_written | Your passport expires soon, so renew it at משרד הפנים before July to avoid any delays. | Your passport expires soon, so renew it at Misrad Hapnim before July to avoid any delays. |
| en-misrad | dictionary | Your passport expires soon, so renew it at Misrad ha-Pnim before July to avoid any delays. | Your passport expires soon, so renew it at Misrad HaPnim before July to avoid any delays. |
