# Chain Alarm Android 버전 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** PC 버전과 같은 규칙과 같은 JSON 형식을 쓰는 Android 앱을 만든다. 앱이 꺼져 있어도 알람이 울리고, 앱 안에서 자체 업데이트할 수 있어야 한다.

**Architecture:** 핵심 로직은 Android 의존성이 없는 Kotlin 코드(`core/`)로 두고 JVM 단위 테스트로 검증한다. 구조는 PC 버전의 `model`, `schedule`, `store`, `engine`을 그대로 옮긴다. Android 연결부는 다음과 같다.
- `AlarmScheduler`: 가장 가까운 알람 하나만 `setAlarmClock`으로 예약
- `AlarmReceiver`, `SystemReceiver`: 알람 수신, 부팅·시간 변경·앱 업데이트 시 재예약
- `RingService`: 포그라운드 서비스. 알람음, 진동, 전체 화면 알림
- `RingActivity`: 잠금 화면 위 알람 화면(완료/미루기)
- `MainActivity`: Compose UI
- `Updater`: GitHub Releases에서 APK를 받아 설치

**Tech Stack:**
- Gradle 8.11.1(wrapper), AGP 8.10.1, Kotlin 2.0.21(compose 플러그인)
- Compose BOM 2024.09.00(Material3)
- core-ktx 1.13.1, activity-compose 1.8.2, lifecycle-runtime-ktx 2.8.3
- 테스트: JUnit 4.13.2, org.json 20240303(JVM 테스트용 실제 구현)
- 빌드 JDK: Android Studio JBR 21

**Spec:** `docs/superpowers/specs/2026-12-20-chain-alarm-design.md` (§5 동작 규칙, §6 JSON, §8 모바일, §9 릴리스)

## Global Constraints
- 패키지: `com.sst.chainalarm`
- SDK: minSdk 26, compileSdk 35, targetSdk 35
- 버전: versionName "1.0.0", versionCode 10000 (= major·10000 + minor·100 + patch)
- 데이터: `filesDir`의 `data.json`, `state.json`, `sounds/`. 키와 값 형식은 PC와 동일하다.
  - `bases`와 `due`는 epoch 초(Double)
  - 요일은 월=0
  - 체인 간격 상한은 7일
  - 미루기는 1~30분
- 업데이트 API: `https://api.github.com/repos/IaraY6009/Chain-Alarm/releases/latest`, 파일 이름 `ChainAlarm.apk`
- 릴리스 서명 키스토어는 저장소 밖에 둔다: `%USERPROFILE%\.chainalarm\release.jks`
  - 경로와 비밀번호는 `android/keystore.properties`에 적는다(gitignore)
- 화면 문구는 한국어로 쓴다.
- 테스트 명령: `cd android && ./gradlew testDebugUnitTest`
- 빌드 명령: `./gradlew assembleRelease`

## Review Focus
1. **앱이 꺼진 상태에서 알람이 울린 뒤:** 다음 알람이 반드시 다시 예약되어야 체인이 이어진다. → Task 2 `afterTickNextIsScheduled`. 실제 기기 확인은 Task 6.
2. **재부팅이나 시간 변경 뒤:** 예약을 다시 건다. 꺼져 있던 동안 지난 알람은 울리지 않고 "놓친 알람" 알림으로 보여 준다. → Task 2 `collectSplitsMissed`
3. **PC에서 내보낸 JSON을 가져올 때:** 그대로 읽혀야 한다. 문자열 boolean처럼 잘못된 형식이면 거절한다. → Task 1 `readsPcExport`, `rejectsStringBoolean`
4. **저장 파일이 손상되었을 때:** 앱이 죽지 않고, 백업한 뒤 새로 시작한다. → Task 1 `corruptStateResets`
5. **알람이 연달아 울릴 때:** 큐에 쌓아 하나씩 응답할 수 있어야 하고, 마지막 알람에 응답해야 소리가 멈춘다. → Task 4에서 수동 확인

---

### Task 1: 프로젝트 뼈대 + core 모델/저장소
**Files:**
- Gradle 파일들: `android/settings.gradle.kts`, `android/build.gradle.kts`, `android/app/build.gradle.kts`, `android/gradle.properties`, wrapper
- `app/src/main/java/com/sst/chainalarm/core/Model.kt`, `core/Store.kt`
- 테스트: `app/src/test/java/com/sst/chainalarm/core/ModelStoreTest.kt`

**Produces:**
- `data class Anchor(days: List<Int>, hour: Int, minute: Int, repeat: Boolean, label: String, sound: String?)`
- `data class Step(label: String, offsetSec: Int, sound: String?, enabled: Boolean)`
- `data class Template(id, name, type: String, enabled: Boolean, snoozeMin: Int, anchor: Anchor?, steps: List<Step>)`. 메서드: `toJson(): JSONObject`, `companion fromJson(JSONObject)`(잘못되면 IllegalArgumentException), `alarms(): List<Alarm(offsetSec, label, sound, enabled)>`
- `class Store(dir: File)`
  - 속성: `templates: MutableList<Template>`, `state: State`, `recovered: List<File>`
  - 메서드: `load()`, `save(data: Boolean = true)`, `get(id)`, `add(t)`, `remove(id)`, `addLog(...)`, `exportJson(): String`, `importJson(text): Int`
  - `State(bases: MutableMap<String, Double>, snoozes: MutableList<Snooze>, lastSeen: Double?, log: MutableList<LogEntry>)`
- 규칙은 PC와 같다. 가져온 템플릿은 꺼진 상태로 추가하고, id가 겹치면 새 id를 붙이고, 형식 오류가 하나라도 있으면 아무것도 추가하지 않는다.
- PC의 남은 문제 중 하나를 여기서 해결한다: boolean 자리에 `true`/`false`가 아닌 값이 오면 거절한다.

- [ ] 테스트: `roundTrip`, `rejectsInvalid`(type, snooze 0/31, hour 24, day 7, offset 0 또는 7일 초과, 문자열 boolean), `alarmsCumulative`, `readsPcExport`(PC에서 만든 JSON 문자열 그대로), `importInvalidAddsNothing`, `corruptStateResets`, `removeClearsState`
- [ ] RED 확인 → 구현 → GREEN 확인 → 커밋 `feat(android): project skeleton, model and store`

### Task 2: core 시간 계산 + 엔진
**Files:** `core/Schedule.kt`, `core/Engine.kt`. 테스트 `ScheduleTest.kt`, `EngineTest.kt`

**Produces:**
- `data class Ring(whenSec: Double, templateId: String, index: Int)`
- `anchorOccurrences(a, start: LocalDateTime, end: LocalDateTime)`, `firstOccurrenceAfter(a, t)`, `ringsBetween(t, base, start, end)`(`start < when <= end`), `chainEnd(t, base)`, `usesBase(t)`
- `class Engine(store: Store, clock: () -> LocalDateTime)`
  - `collect(): Collected(ring: List<Ring>, missed: List<Ring>)`: `lastSeen`부터 now까지의 알람과 기한이 지난 snooze를 모은다. 2분 이내의 알람은 ring, 더 오래된 알람은 missed로 나눈다. 끝난 1회성 체인은 끈다. `lastSeen`을 갱신하고 저장한다.
  - `nextRingTime(): LocalDateTime?`
  - `setEnabled(id, on)`, `snooze(ring, minutes)`, `complete(ring)`
- [ ] 테스트: PC의 `test_schedule`/`test_engine` 케이스를 옮긴다(자정 넘김, 창 이전 anchor, 비활성 step, 동적 base, 1회 base, 자동 비활성, 미루기 재울림과 범위, `collectSplitsMissed`, `afterTickNextIsScheduled`). 마지막 테스트는 collect 뒤 `nextRingTime`이 다음 체인 알람 시각인지 확인한다.
- [ ] RED → 구현 → GREEN → 커밋 `feat(android): schedule and engine`

### Task 3: 예약과 수신 (AlarmManager)
**Files:** `AlarmScheduler.kt`, `AlarmReceiver.kt`, `SystemReceiver.kt`, `Repo.kt`(프로세스 싱글턴: Store와 Engine, 동기화), `AndroidManifest.xml`
- `AlarmScheduler.reschedule(ctx)`: `nextRingTime`이 있으면 `setAlarmClock(AlarmClockInfo(ms, 메인 화면 PendingIntent), 수신 PendingIntent)`, 없으면 취소한다. 권한이 없으면(`canScheduleExactAlarms` false) `setAndAllowWhileIdle`로 대체한다.
- `AlarmReceiver`:
  1. `collect()`를 실행한다.
  2. ring마다 `RingService`를 시작한다.
  3. missed가 있으면 "놓친 알람" 알림을 띄운다.
  4. `reschedule`한다.
- `SystemReceiver`: `BOOT_COMPLETED`, `TIME_SET`, `TIMEZONE_CHANGED`, `MY_PACKAGE_REPLACED`를 받아 AlarmReceiver와 같은 처리를 한다.
- 권한:
  - `USE_EXACT_ALARM`, `SCHEDULE_EXACT_ALARM`(maxSdk 32)
  - `RECEIVE_BOOT_COMPLETED`, `POST_NOTIFICATIONS`, `USE_FULL_SCREEN_INTENT`
  - `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MEDIA_PLAYBACK`
  - `VIBRATE`, `WAKE_LOCK`, `INTERNET`, `REQUEST_INSTALL_PACKAGES`
- [ ] `assembleDebug`가 성공한다. → 커밋 `feat(android): alarm scheduling and receivers`

### Task 4: 알람 울림 (서비스 + 잠금 화면 액티비티)
**Files:** `RingService.kt`, `RingActivity.kt`, `Notifications.kt`
- `RingService`: 큐로 알람을 받는다.
  - 소리: `MediaPlayer`(USAGE_ALARM, 반복). 알람음은 sounds 폴더의 파일, 없으면 기본 알람 소리(`RingtoneManager.TYPE_ALARM`)를 쓴다.
  - 진동: 반복 패턴
  - 알림: 전체 화면 알림. 알림의 [완료]/[미루기] 버튼이 서비스로 처리 요청을 보낸다.
  - 큐가 비면 소리를 멈추고 서비스를 끝낸다.
  - 처리가 끝날 때마다 `reschedule`한다.
- `RingActivity`: `setShowWhenLocked`, `setTurnScreenOn`. 템플릿 이름과 라벨을 보여 주고, [완료] 버튼과 [미루기 N분] 버튼(−/+로 1~30분 조절)을 둔다.
- [ ] 빌드한다. → 커밋 `feat(android): ringing service and lock-screen activity`

### Task 5: 메인 화면 (Compose) + 가져오기/내보내기 + 알람음 + 업데이트
**Files:** `MainActivity.kt`, `ui/TemplateList.kt`, `ui/TemplateEditor.kt`, `Updater.kt`, `res/xml/file_paths.xml`
- 목록:
  - 각 템플릿 카드에 이름, 종류, 시작 정보, 켜기 스위치, 다음 알람 시각을 표시한다.
  - 상단에 업데이트 배너와 권한 안내(알림, 전체 화면 알림)를 둔다.
- 편집기:
  - 종류, 이름, 시작 시각(TimePicker 다이얼로그), 요일 칩, 반복, 시작 알람 이름과 알람음
  - 체인 알람 목록: 간격 텍스트(PC와 같은 `parseDuration`), 이름, 알람음, 켜기/끄기, 삭제, 추가
  - 미루기 분, 저장, 삭제(확인 대화상자)
- 메뉴:
  - 내보내기: `CreateDocument`
  - 가져오기: `OpenDocument`
  - 알람음 추가: `OpenDocument audio/*`로 고른 파일을 sounds 폴더로 복사
- `Updater`:
  - `check(current)`: 최신 릴리스에서 `ChainAlarm.apk` URL을 찾는다.
  - `download`: `cacheDir/update.apk`에 받고 크기를 검증한다.
  - `install`: FileProvider로 시스템 설치 화면을 연다. 설치 권한이 없으면 설정 화면으로 안내한다.
- `parseDuration`과 `parseVersion`은 `core/Text.kt`에 두고 단위 테스트한다(PC와 같은 케이스).
- [ ] 테스트 RED → GREEN → 빌드 → 커밋 `feat(android): main ui, import/export, sounds, self update`

### Task 6: 서명 릴리스 빌드 + 에뮬레이터 검증 + 문서
- 키스토어를 만든다: `keytool -genkeypair`(RSA 2048, 유효기간 10000일). 위치는 Global Constraints대로 하고, 비밀번호는 무작위로 정한다.
- `assembleRelease`로 `ChainAlarm.apk`를 만든다(`android/app/build/outputs/apk/release/`).
- 에뮬레이터(Medium_Phone_API_36.0) 검증:
  1. APK를 설치하고 권한을 허용한다.
  2. 동적 체인 템플릿을 만든다. 테스트용 JSON을 가져오거나 UI로 만든다.
  3. 켠 뒤 앱 프로세스를 강제로 종료한다(`am kill`).
  4. 알람이 울리는지 확인한다(`dumpsys alarm`, 화면 캡처).
- README에 Android 섹션과 릴리스 절차(키스토어 백업 경고 포함)를 추가한다.
- [ ] 커밋 `build(android): signed release and docs`
