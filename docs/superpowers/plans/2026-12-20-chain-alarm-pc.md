# Chain Alarm PC 버전 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Windows 콘솔용 Chain Alarm을 만든다. 정적 알람, 정적/동적 체인, 템플릿 관리, 미루기, 완료, JSON 가져오기/내보내기, 앱 안 자체 업데이트를 지원하고 exe 하나로 배포한다.

**Architecture:** 시간 계산은 순수 함수 모듈(`schedule.py`)에 모아 테스트한다. 스케줄러 스레드는 다음 알람까지 `Event.wait`로 잠들고, 메인 스레드는 `input()`으로 메뉴를 처리한다. 울리는 알람은 큐로 메인 스레드에 넘긴다.

**Tech Stack:** Python 3.13 표준 라이브러리만 사용(`winsound`, `ctypes`, `urllib`, `threading`, `json`). 테스트는 `unittest`, 빌드는 PyInstaller.

**Spec:** `docs/superpowers/specs/2026-12-20-chain-alarm-design.md`

## Global Constraints
- 런타임 의존성은 표준 라이브러리만 쓴다.
- 대기 중 폴링 금지. 스케줄러는 `Event.wait(min(남은 초, 60))`로만 대기한다.
- 데이터 경로: `%APPDATA%\ChainAlarm\` (`data.json`, `state.json`, `sounds\`). 테스트에서는 임시 폴더를 주입한다.
- JSON schema 1(설계서 §6)을 그대로 따른다. 요일은 월=0 ~ 일=6.
- 미루기 범위는 1~30분이다. `snooze_min` 기본값은 5다.
- 업데이트 API: `https://api.github.com/repos/IaraY6009/Chain-Alarm/releases/latest`, 파일 이름 `ChainAlarm.exe`, 태그 형식 `vX.Y.Z`.
- 버전은 `chainalarm/__init__.py`의 `__version__ = "1.0.0"`에서 관리한다.
- 사용자에게 보이는 문구는 한국어로 쓴다.
- 테스트 실행 명령: `cd pc && python -m unittest -v`

## Review Focus
1. 체인이 자정이나 요일 경계를 넘을 때(예: 23:50 기준 + 30분): 다음 날 00:20에 울려야 한다. → Task 2 `test_chain_crosses_midnight`
2. 프로그램이 체인 중간에 재시작될 때: 이미 시작된 반복 체인의 남은 알람은 계속 울려야 한다. → Task 2 `test_rings_from_anchor_before_window`
3. 파일이 손상되었거나 없을 때: 프로그램이 죽지 않고, 손상된 파일은 `.bak`로 옮긴 뒤 빈 상태로 시작한다. → Task 3 `test_corrupt_data_is_backed_up`
4. 가져온 JSON의 형식이 잘못되었을 때(type 오류, 미루기 값 범위 밖): 아무것도 추가하지 않고 오류 메시지를 낸다. → Task 1 `test_invalid_rejected`, Task 3 `test_import_invalid_adds_nothing`
5. 업데이트 확인 중 네트워크 오류가 날 때: 조용히 "확인 실패"로 처리하고 앱은 계속 동작한다. → Task 6 `test_check_network_error_returns_none`

---

### Task 1: 데이터 모델
**Files:** Create `pc/chainalarm/__init__.py`, `pc/chainalarm/model.py`. Test `pc/tests/test_model.py`.

**Interfaces — Produces:**
- `@dataclass Anchor(days: list[int], hour: int, minute: int, repeat: bool, label: str = "", sound: str | None = None)`
- `@dataclass Step(label: str, offset_sec: int, sound: str | None = None, enabled: bool = True)`
- `@dataclass Template(id: str, name: str, type: str, enabled: bool, snooze_min: int, anchor: Anchor | None, steps: list[Step])`
- `TYPES = ("static", "static_chain", "dynamic_chain")`
- `Template.to_dict() -> dict`, `Template.from_dict(d: dict) -> Template`. 유효하지 않으면 `ValueError`(한국어 메시지)를 던진다.
- `new_id() -> str` (uuid4 hex)
- `Template.alarms() -> list[tuple[int, str, str | None, bool]]`: (기준 시각부터의 누적 초, 라벨, 사운드, 활성 여부). 순서는 anchor(있으면)가 먼저 오고 steps가 뒤따른다. 이 목록의 인덱스가 곧 알람 인덱스다.

- [ ] Step 1: 테스트를 쓴다.
  - `test_roundtrip`: 세 가지 type 모두 `from_dict(t.to_dict()) == t`
  - `test_invalid_rejected`: 다음 경우 `ValueError`가 나야 한다. 알 수 없는 type, `snooze_min`이 0 또는 31, hour 24, days에 7, `dynamic_chain`인데 steps가 비어 있음, `static`/`static_chain`인데 anchor가 None, 음수 `offset_sec`
  - `test_alarms_cumulative`: static_chain(anchor + steps offset 600, 300) → 누적 초가 `[0, 600, 900]`
  - `test_dynamic_alarms`: dynamic_chain(steps 60, 120) → 누적 초가 `[60, 180]`
- [ ] Step 2: 실행해서 실패하는지 확인한다.
- [ ] Step 3: 구현한다.
- [ ] Step 4: 통과하는지 확인한다.
- [ ] Step 5: 커밋한다. `feat(pc): data model`

### Task 2: 시간 계산 (순수 함수)
**Files:** Create `pc/chainalarm/schedule.py`. Test `pc/tests/test_schedule.py`.

**Interfaces — Consumes:** Task 1. **Produces:**
- `@dataclass(frozen=True) Ring(when: datetime, template_id: str, index: int)`
- `anchor_occurrences(a: Anchor, start: datetime, end: datetime) -> list[datetime]`: [start, end] 구간에서 a.days(비어 있으면 매일)에 해당하는 hour:minute 시각들
- `first_occurrence_after(a: Anchor, t: datetime) -> datetime`: t보다 뒤에 오는 첫 occurrence. 1회 알람을 활성화할 때 기준 시각으로 쓴다.
- `rings_between(t: Template, base: datetime | None, start: datetime, end: datetime) -> list[Ring]`: `start < when <= end`이고 활성 상태인 알람만, 시간순으로 반환한다. 기준 시각은 다음과 같이 정한다.
  - 반복 anchor: `[start - 체인 길이, end]` 구간의 occurrence들
  - 그 밖의 경우(동적 체인, 1회 anchor): 인자로 받은 `base` 하나. None이면 빈 목록
  - `t.enabled == False`이면 빈 목록
- `chain_end(t: Template, base: datetime) -> datetime`: base + 마지막 누적 초

- [ ] Step 1: 테스트를 쓴다(datetime은 naive 로컬 시각).
  - `test_weekday_filter`: 월·수 08:00, 구간 2026-12-21(월) 00:00 ~ 12-27 → `[12-21 08:00, 12-23 08:00]`
  - `test_empty_days_means_daily`
  - `test_chain_crosses_midnight`: 매일 23:50, step 1800초 → 12-21 00:20에 index 1 Ring
  - `test_rings_from_anchor_before_window`: 08:00 기준, steps 3600·3600, 구간 08:30~10:00 → index 1(09:00), 2(10:00)만 포함하고 anchor는 제외
  - `test_disabled_step_skipped_but_counts_time`: 가운데 step이 비활성 → 해당 Ring은 빠지고 다음 step 시각은 그대로
  - `test_dynamic_uses_base`: base 10:00, steps 60·60 → 10:01, 10:02. base None → []
  - `test_first_occurrence_after`: 월 08:00, t=월 08:00 정각 → 다음 주 월 08:00
- [ ] Step 2: 실패 확인 → Step 3: 구현 → Step 4: 통과 확인
- [ ] Step 5: 커밋한다. `feat(pc): schedule calculation`

### Task 3: 저장소 (data/state/가져오기·내보내기)
**Files:** Create `pc/chainalarm/store.py`. Test `pc/tests/test_store.py`.

**Interfaces — Consumes:** Task 1. **Produces:**
- `default_dir() -> Path` (`%APPDATA%\ChainAlarm`)
- `class Store(dir: Path)`
  - 속성: `templates: list[Template]`, `state: dict`
  - `state`의 키: `"bases": {id: epoch초}`, `"snoozes": [{"template_id","index","due"}]`, `"last_seen": epoch초 | None`, `"log": [{"template_id","index","at","action"}]`. log는 최근 200개만 유지한다.
  - `load()`, `save()`: 임시 파일에 쓴 뒤 `os.replace`로 바꿔치기한다.
  - `get(id) -> Template | None`, `add(t)`, `remove(id)`: 삭제할 때 state의 bases와 snoozes에 남은 해당 항목도 함께 지운다.
  - `export_json(path)`: schema 1 형식으로 내보낸다.
  - `import_json(path) -> int`: 추가한 개수를 반환한다. id가 겹치면 새 id를 붙인다. 형식 오류가 있으면 `ValueError`를 던지고 아무것도 추가하지 않는다.
  - `sounds_dir -> Path`

- [ ] Step 1: 테스트를 쓴다. 모두 `tempfile.TemporaryDirectory`를 쓴다.
  - `test_save_load_roundtrip`
  - `test_missing_files_start_empty`
  - `test_corrupt_data_is_backed_up`: data.json이 `"{"`일 때 → 빈 상태로 시작하고 `data.json.bak`이 생긴다.
  - `test_remove_clears_state`
  - `test_export_import_adds_with_new_ids`: 같은 파일을 두 번 가져오면 템플릿 수가 2배가 되고 id는 모두 다르다.
  - `test_import_invalid_adds_nothing`: 3개 중 1개가 잘못됨 → `ValueError`, 템플릿 수는 그대로
- [ ] Step 2~4: 실패 확인 → 구현 → 통과 확인
- [ ] Step 5: 커밋한다. `feat(pc): store and json import/export`

### Task 4: 스케줄러 엔진
**Files:** Create `pc/chainalarm/engine.py`. Test `pc/tests/test_engine.py`.

**Interfaces — Consumes:** Task 2, 3. **Produces:**
- `class Engine(store: Store, on_ring: Callable[[Ring], None], clock: Callable[[], datetime] = datetime.now)`
- `tick() -> float`: 다음 순서로 처리한 뒤, 다음 이벤트까지 남은 초를 반환한다(최대 60).
  1. `last_seen`부터 now까지 울려야 할 Ring과 기한이 지난 snooze를 찾아 `on_ring`을 호출한다.
  2. 기준 시각 기반 템플릿(동적 체인, 1회 anchor)의 `chain_end <= now`이면 비활성화하고 base를 지운다.
  3. `last_seen = now`로 갱신하고 저장한다.
- `startup() -> list[Ring]`: 처음 실행할 때 `last_seen`부터 now까지의 Ring을 **울리지 않고** "놓친 알람"으로 반환한다. 이후 `last_seen = now`로 갱신한다.
- `set_enabled(id, on: bool)`: 켤 때 기준 시각을 정한다. 동적 체인은 `base = now`, 1회 anchor는 `base = first_occurrence_after(now)`. 끌 때는 base와 해당 snooze를 지운다. 처리 후 `wake()`를 호출한다.
- `snooze(ring: Ring, minutes: int)`: 1~30이 아니면 `ValueError`를 던진다. snooze에 `due = now + minutes`를 추가하고 log에 `"snooze"`를 기록한다.
- `complete(ring: Ring)`: log에 `"done"`을 기록한다.
- `run(stop: threading.Event)`: 스레드 루프. `tick()`이 반환한 시간만큼 `self._wake.wait()`로 대기한다.
- `wake()`: 데이터가 바뀌었을 때 즉시 다시 계산하도록 깨운다.
- `next_ring_time() -> datetime | None`: 메뉴에 표시하는 용도

- [ ] Step 1: 테스트를 쓴다. 가짜 clock과 임시 Store를 쓴다.
  - `test_tick_fires_due_ring_once`: 같은 시각에 `tick`을 두 번 호출해도 `on_ring`은 1회만 호출된다.
  - `test_dynamic_enable_sets_base_and_autodisables`: 활성화 후 steps 60·60 → 61초에 1회, 121초에 1회 울리고 그 뒤 `enabled == False`
  - `test_snooze_refires`: snooze 5분 → 5분 후 `tick`에서 같은 Ring을 다시 울린다. 다음 체인 시각은 바뀌지 않는다.
  - `test_snooze_range`: 0과 31은 `ValueError`
  - `test_startup_reports_missed_without_ringing`
  - `test_tick_returns_at_most_60`
- [ ] Step 2~4: 실패 확인 → 구현 → 통과 확인
- [ ] Step 5: 커밋한다. `feat(pc): scheduler engine`

### Task 5: 알람음
**Files:** Create `pc/chainalarm/sound.py`. Test `pc/tests/test_sound.py`.

**Interfaces — Produces:**
- `ensure_default(sounds_dir: Path) -> Path`: `default.wav`가 없으면 `wave` 모듈로 880Hz 비프 패턴 1초를 생성한다(0.15초 켜짐 / 0.1초 꺼짐 반복, 16bit mono 22050Hz).
- `add_sound(sounds_dir, src: Path) -> str`: 파일을 sounds 폴더로 복사하고 파일 이름을 반환한다. 같은 이름이 있으면 `이름(2).확장자` 형식으로 바꾼다.
- `resolve(sounds_dir, name: str | None) -> Path`: 파일이 없거나 name이 None이면 기본 알람음을 반환한다.
- `class Player`: `play_loop(path)`, `stop()`
  - wav는 `winsound.PlaySound(path, SND_FILENAME|SND_ASYNC|SND_LOOP)`로 재생한다.
  - 그 밖의 형식은 `ctypes.windll.winmm.mciSendStringW`로 `open "..." type mpegvideo alias ca` 후 `play ca`를 한다. 반복을 위해 0.5초 간격으로 `status ca mode`를 확인하고, 재생이 끝나 있으면 `seek ca to start`, `play ca`를 다시 보낸다. 이 확인은 울리는 동안에만 돈다.

- [ ] Step 1: 테스트를 쓴다. `test_default_generated_valid_wav`(wave로 열어서 확인), `test_add_sound_dedup`, `test_resolve_fallback`. Player는 수동으로 검증한다.
- [ ] Step 2~4: 실패 확인 → 구현 → 통과 확인
- [ ] Step 5: 커밋한다. `feat(pc): alarm sounds`

### Task 6: 자체 업데이트
**Files:** Create `pc/chainalarm/updater.py`. Test `pc/tests/test_updater.py`.

**Interfaces — Produces:**
- `parse_version(tag: str) -> tuple[int, int, int]`: `"v1.2.3"` → `(1, 2, 3)`
- `@dataclass Release(version: str, url: str)`
- `check(current: str, fetch: Callable[[str], bytes] = _http_get) -> Release | None`: 최신 버전이 더 높고 `ChainAlarm.exe` 파일이 있을 때만 Release를 반환한다. 예외가 나면 None을 반환한다.
- `apply(rel: Release, exe: Path, fetch=_http_get) -> None`:
  1. `exe.with_suffix(".exe.new")`로 내려받는다.
  2. 크기가 0이면 `RuntimeError`를 던진다.
  3. 실행 중인 exe를 `.exe.old`로 이름을 바꾸고, `.new`를 `exe`로 바꾼다.
  4. `subprocess.Popen([exe])`로 새 버전을 실행한다.
- `cleanup_old(exe: Path)`: `.exe.old`가 있으면 지운다. 실패하면 무시한다.
- `is_frozen() -> bool`: `getattr(sys, "frozen", False)`
- HTTP 요청에는 `User-Agent: ChainAlarm-Updater`, timeout 10초를 쓴다.

- [ ] Step 1: 테스트를 쓴다. 가짜 fetch를 쓴다.
  - `test_newer_release_found`
  - `test_same_or_older_none`
  - `test_missing_asset_none`
  - `test_check_network_error_returns_none`
  - `test_apply_swaps_files`: 임시 폴더의 가짜 exe를 쓰고 Popen은 mock 처리
- [ ] Step 2~4: 실패 확인 → 구현 → 통과 확인
- [ ] Step 5: 커밋한다. `feat(pc): self update`

### Task 7: 콘솔 UI와 진입점
**Files:** Create `pc/chainalarm/ui.py`, `pc/chainalarm/__main__.py`, `pc/run.py`(PyInstaller 진입용 `from chainalarm.__main__ import main; main()`). Test `pc/tests/test_ui.py`.

**Interfaces — Consumes:** Task 1~6. **Produces:** `main()`.
- 메인 메뉴
  - 상단: 버전, 다음 알람 시각, 업데이트가 있으면 표시
  - 메뉴: `1 템플릿 목록  2 템플릿 추가  3 수정  4 활성화/비활성화  5 삭제  6 알람음 추가  7 내보내기  8 가져오기  9 업데이트  0 종료`
  - 목록에는 각 템플릿의 번호, 이름, 종류(일반/정적 체인/동적 체인), 활성 여부, 알람 수를 표시한다.
  - 수정에서는 이름, 미루기 분, anchor, step 추가·삭제·수정, step 개별 활성화를 할 수 있다.
- 시간 입력 `parse_duration(s) -> int`: `"1h30m"`, `"45m"`, `"90s"`, `"1:30:00"`을 받는다. 0 이하이면 `ValueError`를 던진다.
- 요일 입력 `parse_days(s) -> list[int]`: `"월수금"`, `"0,2,4"`를 받는다. 빈 문자열이면 매일이다.
- 알람 처리
  - `on_ring`이 호출되면 Ring을 `queue.Queue`에 넣고, 배너를 출력하고, 알람음을 재생하고, 창을 앞으로 가져온다(`FlashWindowEx` + `SetForegroundWindow`, 콘솔 핸들은 `GetConsoleWindow`).
  - 배너: `⏰ [템플릿 이름] 라벨  (Enter를 눌러 응답)`
  - 모든 입력은 `ask()` 래퍼를 거친다. 입력을 받은 뒤 큐가 비어 있지 않으면 알람 응답 화면을 먼저 처리한다: `1 완료  2 미루기(기본 N분)`. 큐가 비면 소리를 멈춘다.
- 시작할 때
  1. 기본 알람음을 확인하고 `.old` 파일을 정리한다.
  2. 놓친 알람을 표시한다.
  3. 엔진 스레드(daemon)를 시작한다.
  4. 업데이트 확인 스레드(daemon)를 시작한다.
- 업데이트 메뉴: frozen이 아니면 "소스 실행 중입니다. git pull로 업데이트하세요."를 출력한다. frozen이면 `apply`를 실행한 뒤 `sys.exit(0)`한다.

- [ ] Step 1: 테스트를 쓴다.
  - `test_parse_duration`: `"1h30m"→5400`, `"45m"→2700`, `"90s"→90`, `"1:30:00"→5400`, `"0m"`은 ValueError
  - `test_parse_days`: `"월수금"→[0,2,4]`, `""→[]`
- [ ] Step 2~4: 실패 확인 → 구현 → 통과 확인
- [ ] Step 5: 수동으로 확인한다. `cd pc && python -m chainalarm`을 실행하고 다음을 본다.
  - 동적 체인(10초, 10초)을 만들어 활성화하면 10초 뒤 알람이 울리고, 완료할 수 있다.
  - 두 번째 알람에서 미루기 1분을 하면 1분 뒤 다시 울린다.
  - 대기 중 작업 관리자에서 CPU 0%를 확인한다.
- [ ] Step 6: 커밋한다. `feat(pc): console ui`

### Task 8: exe 빌드와 문서
**Files:** Create `pc/build.bat`, `README.md`, `.gitignore`.
- `build.bat`: `python -m PyInstaller --onefile --console --name ChainAlarm run.py` → `dist\ChainAlarm.exe`
- `.gitignore`: `build/`, `dist/`, `*.spec`, `__pycache__/`, `keystore.properties`, `*.jks`
- README에 실행 방법, 릴리스 절차(`gh release create vX.Y.Z pc/dist/ChainAlarm.exe`), JSON 형식 링크를 적는다.
- [ ] Step 1: 빌드한다. exe를 실행하고 메뉴가 뜨는지, 대기 중 메모리가 몇 MB인지 확인한다.
- [ ] Step 2: 전체 테스트를 통과하는지 확인한다.
- [ ] Step 3: 커밋한다. `build(pc): pyinstaller build and docs`
