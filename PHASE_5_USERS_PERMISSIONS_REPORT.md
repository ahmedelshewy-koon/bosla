# Phase 5 — Organization Users & Store Permissions

## القرار

**Ready for next internal phase**

## الفجوة التي وُجدت قبل التنفيذ

- كان `User.role=admin` هو الحماية العامة الوحيدة في عدة مسارات.
- عضوية المنظمة كانت تدعم `admin/viewer` فقط، ولم توجد عضوية مستقلة لكل متجر.
- Store Selector كان يعرض كل متاجر المنظمة للمستخدم ذي العضوية الفعالة.
- صفحة `/users` كانت إدارة عامة وتطلب من المدير تعيين كلمة مرور.
- لم تكن صلاحيات Analyst/Viewer مرتبطة فعليًا بمتجر محدد.

## التنفيذ الفعلي

- إضافة `StoreMembership` كصلاحية صريحة وSoft-deactivatable لكل `(user, store)`.
- إضافة أدوار المتجر: `admin`, `analyst`, `viewer`.
- الإبقاء على `User.role=admin` كـ Global Admin متوافق مع النظام الحالي.
- الإبقاء على `OrganizationMembership.role=admin` كـ Organization Admin.
- إضافة مصفوفة مركزية في `app/core/permissions.py`.
- حماية الوصول بالـBackend من خلال المنظمة والمتجر والعضوية الفعالة، وليس من role يرسله Frontend.
- Global Admin يرى كل المؤسسات والمتاجر، وكل دخول إداري لمتجر يسجل `admin_store_access`.
- Organization Admin يدير المستخدمين داخل منظمته فقط.
- Store Admin يدير إعدادات متجره؛ Analyst يقرأ ويصدر ويرفع/يعالج؛ Viewer للقراءة فقط.
- فصل `User` تمامًا عن `Employee`؛ لم تتم إضافة أي علاقة تلقائية بينهما.
- إضافة `last_login_at` و`created_by_id` للمستخدم.
- تسجيل آخر دخول ناجح.
- إنشاء المستخدم الجديد كبروفايل داخلي موقوف، ببريد normalized، ودون مطالبة المدير بكلمة مرور.
- المستخدم الموجود يعاد استخدامه ويضاف إلى المنظمة دون إنشاء سجل User مكرر.
- جميع تغييرات الأدوار والمتاجر Atomic، وتبطل Refresh Sessions للمستخدم المتأثر.
- لا حذف نهائي للمستخدم أو العضوية.
- حماية آخر Organization Admin وآخر Store Admin ومنع تعديل المستخدم لصلاحياته بنفسه.
- صفحة عربية/إنجليزية جديدة على `/settings/users` مع redirect من `/users`.
- الجدول يعرض الاسم والبريد والحالة ونوع الإدارة والمتاجر والأدوار وآخر دخول وتاريخ الإضافة ومن أضافه وحالة الدعوة.
- بحث وفلترة بالحالة والمتجر وPagination من الخادم.
- استعلام القائمة مجمع دون N+1.
- Store Selector و`/auth/me` يعيدان المتاجر الفعالة المصرح بها فقط، مع `access_role`.
- قائمة My Stores API تُفلتر أيضًا حسب صلاحيات المتجر.

## Invitation Flow

لم يُنفذ Invitation Flow عمدًا. لا توجد دعوة أو token أو إرسال بريد. الحساب الجديد يظهر
`invite_status=not_created` ويظل حسابًا داخليًا موقوفًا إلى أن تُنفذ آلية التفعيل الداخلية
الآمنة في مرحلة لاحقة. لذلك اختبارات expiry/replay/cancel/one-time-use غير منطبقة.

## Migration

- السابق: `0019_my_stores`
- الحالي: `0020_org_users_permissions`
- أضاف أعمدة المستخدم وجدول `store_memberships` وقيوده وفهارسه.
- Backfill أعطى العضويات الحالية صلاحية مكافئة على متاجر منظمتها:
  Organization Admin → Store Admin، وViewer → Store Viewer.
- نجح `empty → head` وupgrade عبر revisions السابقة على SQLite وPostgreSQL.
- Schema drift على `bosla_fresh`: `0`.

## Audit Trail

الأحداث الجديدة/المستخدمة:

- `user_created`
- `membership_added`
- `membership_role_changed`
- `membership_deactivated`
- `membership_reactivated`
- `admin_store_access`

الميتاداتا لا تحتوي كلمات مرور أو JWTs أو Refresh Tokens أو invitation tokens أو credentials.
أحداث invitation لم تُضف لأن Invitation Flow غير منفذ.

## اختبارات العزل والأمان

- Global Admin والوصول الإداري المدقق.
- Organization Admin isolation.
- Store Admin/Analyst/Viewer matrix.
- Cross-organization وcross-store وحماية تعديل headers.
- إنشاء مستخدم جديد وإعادة استخدام مستخدم موجود.
- تطبيع البريد ومنع التكرار العالمي من قيد قاعدة البيانات.
- إضافة/إزالة متجر وتغيير الدور والإيقاف وإعادة التفعيل.
- منع self permission changes.
- حماية آخر Organization Admin وآخر Store Admin.
- إبطال الجلسات بعد تغيير الصلاحيات.
- Store Selector وMy Stores يعرضان المسموح فقط.
- Backend pagination/search/status/store filters.
- عدم طلب كلمة مرور في واجهة المدير.
- فصل Users عن Shift Employees.
- العربية والإنجليزية وRTL عبر بنية i18n الحالية واختباراتها.

## نتائج البوابات

- Full backend: `272 passed, 11 skipped`.
- Focused authorization/isolation: ناجح.
- PostgreSQL parity: `11 passed`.
- Ruff: ناجح بلا أخطاء.
- Frontend: `63 passed` في `11` ملفات.
- ESLint: `0 errors`، مع `3` warnings قديمة لـ Fast Refresh.
- TypeScript + production build: ناجح.
- Health: `200`.
- Readiness: `200`.
- Schema drift: `0`.
- External connectors: `false`.

## الحالة النهائية لقاعدة البيانات

قاعدة البيانات الوحيدة المستخدمة: `bosla_fresh`.

- Revision: `0020_org_users_permissions`
- users / organizations / stores / organization_memberships: `1 / 1 / 1 / 1`
- store_memberships: `1`
- imports / orders / customers: `0 / 0 / 0`
- لا مستخدمين أو دعوات اختبارية متبقية.
- الحساب الإداري الأساسي فعال.

## ضوابط التسليم

- لم يُنفذ Import حقيقي.
- لم يُرسل بريد.
- لم يُنفذ OAuth أو API sync أو أي ربط خارجي.
- لم يتم Push أو Deployment.
- لم تُضف secrets أو tokens أو قواعد بيانات إلى Git.
- `phase-0-baseline` لم يتغير.
- تعديل `frontend/src/pages/LoginPage.tsx` السابق مستبعد من كل commits.

## أعمال مؤجلة

- Invitation Flow داخلي كامل (hashed one-time token، expiry/cancel/replay protection،
  rate limiting وصفحة تعيين كلمة المرور).
- واجهة Audit Trail مستقلة؛ التسجيل الخلفي موجود.
- تحسينات UI إضافية لحالات الدعوة عندما تنفذ الدعوات فعليًا.
