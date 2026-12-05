# Text Caption — استخراج النص بالزر الأيمن في ويندوز

اضغط بالزر الأيمن على أي ملف صوت أو فيديو ← **استخراج النص** ← يطلع بجانبه:

- **كابشن (srt)** تستورده في CapCut من Captions ← Add Captions، كل سطر بوقته.
- **نص للقراءة (md)**: الكلام كفقرات، وقبل كل فقرة وقتها `[دقائق:ثواني]`.
- أو **الاثنين**.

يفهم العربي واللهجة الخليجية والإنجليزي والمخلوط، ويكتب الكلمات الإنجليزية بحروفها.
بدون موقع، بدون اشتراك، وبدون رفع ملفاتك لأي مكان: كل المعالجة على جهازك.

**[⬇ تحميل TextCaption.zip](https://github.com/Alidev29/Text_Caption/releases/latest/download/TextCaption-portable.zip)**
(ويندوز 10 / 11، 64-بت · حوالي 900 ميجا لأن نموذج الكلام داخله · ما يحتاج إنترنت بعد التحميل)

[English summary below](#english)

---

## التحميل

اضغط **[⬇ تحميل TextCaption.zip](https://github.com/Alidev29/Text_Caption/releases/latest/download/TextCaption-portable.zip)**
فيتحمّل الملف مباشرة (دائمًا آخر إصدار). أو من صفحة **[الإصدارات (Releases)](../../releases/latest)**.

> ⚠️ لا تحمّل "Source code"، فهذا كود البرنامج وليس البرنامج الجاهز.

## التثبيت

1. فك ضغط الملف في أي مكان (مثلًا التنزيلات).
2. اضغط مرتين على **`TextCaption.cmd`**.
   - إذا ظهر "Windows protected your PC": اضغط **More info** ثم **Run anyway**
     (يظهر لأن البرنامج غير موقّع رقميًا).
3. تفتح نافذة سوداء تعرض الخطوات وتنتهي بـ **`Ready.`**
   النصوص فيها بالإنجليزية، لأن هذه النافذة في ويندوز تعرض العربي مقلوبًا.
4. تقدر الآن تحذف المجلد الذي فككته. البرنامج مثبّت في `%LOCALAPPDATA%\Programs\TextCaption`.

## الاستخدام

1. اضغط بالزر الأيمن على ملف صوت أو فيديو
   (mp3, wav, m4a, aac, flac, ogg, opus, wma, amr, mp4, mov, m4v, mkv, 3gp, webm).
   في ويندوز 11: **إظهار المزيد من الخيارات** أو Shift+F10.
2. اختر **استخراج النص** ثم: **كابشن (srt)** أو **نص للقراءة (md)** أو **الاثنين**.
   الثلاثة تأخذ نفس الوقت، الفرق فقط في الملفات اللي تطلع.
3. إشعارات تبين التقدم، ثم يظهر الملف بجانب الأصلي بنفس الاسم (مثل `درس 1.srt`).
   إذا كان فيه ملف بنفس الاسم، ما يُكتب فوقه أبدًا: يطلع الجديد باسم `درس 1 (2).srt`.

- **السرعة:** تقريبًا نصف ساعة لكل ساعة كلام على كرت الشاشة المدمج (مقاسة على
  Ryzen 7 5700U). إذا ما اشتغل الكرت يكمل على المعالج تلقائيًا، أبطأ، ويعطيك إشعار.
- **عدة ملفات:** حتى 15 ملفًا في المرة (حد من ويندوز)، وتُعالج واحدًا بعد الآخر.
- **ملف بدون كلام** (صمت أو موسيقى فقط): ما يطلع ملف، ويظهر إشعار يقول ذلك.

## كابشن من سكربت (تجريبي)

عندك سكربت مكتوب (`.txt`) وسجلت الفيديو وأنت تقرأه؟ حدد **الفيديو والسكربت مع بعض** ←
زر أيمن ← **إرسال إلى ← كابشن من سكربت**. يطلع `.srt` بنص سكربتك وتوقيت كلامك:

- يتحمل إعادة صياغة بسيطة بلهجتك، والكلمات اللي تعيدها.
- الجمل اللي ما قلتها تنحذف، والكلام من برا السكربت ما له كابشن.
- الملاحظات اللي ما تنقال اكتبها بين `[ ]`.
- يستخدم نموذج صغير، فهو أسرع بكثير من استخراج النص العادي.

## التحديث والإزالة

- **التحديث:** فك ضغط النسخة الجديدة واضغط مرتين على `TextCaption.cmd`. يستبدل القديمة تلقائيًا.
- **الإزالة:** افتح cmd في `%LOCALAPPDATA%\Programs\TextCaption` واكتب `TextCaption.cmd --uninstall`، ثم احذف المجلد.
- **سجل الأخطاء:** `%LOCALAPPDATA%\TextCaption\log.txt`

## المكونات والتراخيص

| المكوّن | الترخيص |
|---|---|
| Text Caption | MIT |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) (`whisper-cli`، مع Vulkan) | MIT |
| نموذج Whisper large-v3-turbo من OpenAI (8-بت) | MIT |
| Silero VAD (كشف الكلام) | MIT |
| ffmpeg (نسخة LGPL) | LGPL v2.1+ |
| Python 3.11 | PSF |

<a id="english"></a>
## English

Right-click an audio or video file in Windows Explorer → **استخراج النص** (extract text) →
captions (`.srt`, for CapCut), readable text (`.md`, paragraphs with timestamps), or both,
written next to the file. Arabic (including Gulf dialect), English and mixed speech.
Fully offline: whisper.cpp with Whisper large-v3-turbo runs on the integrated graphics
chip through Vulkan, and falls back to the CPU on its own. Existing files are never
overwritten. Install by extracting the zip and double-clicking `TextCaption.cmd`.
