# Chain Alarm

연결된 알람(체인)을 템플릿으로 관리하는 알람 앱. PC(Windows 창 화면, Python)와 Android(Kotlin) 버전이 있습니다.

- 요구사항: [Chain Alarm.md](Chain%20Alarm.md), [read.md](read.md)
- 설계: [docs/superpowers/specs/2026-12-20-chain-alarm-design.md](docs/superpowers/specs/2026-12-20-chain-alarm-design.md) (JSON 형식은 §6)
- PC 화면(GUI) 설계: [docs/superpowers/specs/2026-12-20-pc-gui-design.md](docs/superpowers/specs/2026-12-20-pc-gui-design.md)

## PC 버전

### 실행
- 배포판: [Releases](https://github.com/IaraY6009/Chain-Alarm/releases)에서 `ChainAlarm.exe`를 내려받아 실행합니다. Python을 설치할 필요가 없습니다.
- 소스로 실행: `cd pc && python -m chainalarm` (Python 3.13)

### 사용법
화면은 갤럭시 시계 앱(One UI)의 알람 화면을 본떠 만들었습니다. 처음 실행하면 **사용 설명**(그림이 움직이는 카드 5장)이 한 번 나오고, ⋮ 메뉴 > 사용 설명 보기로 다시 볼 수 있습니다.
- 위쪽 큰 글씨로 가장 가까운 알람까지 남은 시간("3시간 12분 후에 알람")을 보여 줍니다. **+** 로 템플릿을 추가하고, 줄을 누르면 수정, 오른쪽 스위치로 켜고 끕니다. 줄을 오른쪽 클릭하면 수정·켜기/끄기·삭제 메뉴가 나옵니다.
- **⋮ 메뉴**: 가져오기, 내보내기(템플릿을 골라서, JSON은 Android와 같은 형식), 알람음 관리, 사용 설명 보기, Windows 시작 시 실행, 업데이트 확인, 정보, 종료.
- **알람음 관리**: + 로 소리 파일(wav, mp3 등)을 추가하고, ▶로 미리 듣습니다. [편집]을 누르면 ▲▼로 순서를 바꾸고 이름 바꾸기·삭제를 할 수 있습니다. 이름을 바꾸면 그 소리를 쓰던 알람에도 반영되고, 지운 소리를 쓰던 알람은 기본 알람음으로 바뀝니다.
- **다시 울림(미루기)**: 템플릿마다 1분~30분 사이로 분·초까지 정할 수 있습니다(예: 1분 30초).
- 알람이 울리면 맨 위에 알람 창이 뜹니다. [완료]를 누르거나, 분·초 칸에 직접 입력하거나 −/+ 로 바꿔 [미루기]를 누릅니다. 응답해야 창이 닫힙니다.
- **창을 닫아도 꺼지지 않습니다.** 작업 표시줄 알림 영역(트레이)에 남아 알람이 울립니다. 아이콘을 두 번 누르면 창이 다시 열리고, 오른쪽 클릭 메뉴의 [종료]로 완전히 끕니다. Windows 11에서는 새 아이콘이 처음에 숨겨진 아이콘(^) 안에 들어가므로, 늘 보이게 하려면 끌어서 작업 표시줄에 놓거나 설정 > 개인 설정 > 작업 표시줄에서 켜 주세요.
- **Windows 시작 시 자동 실행**(배포판 exe만): 처음 실행할 때 켜지고, 그 사실을 한 번 안내합니다. ⋮ 메뉴에서 끌 수 있으며, 끌 때는 "PC를 켠 뒤 직접 실행하기 전까지 알람이 울리지 않는다"는 경고에 동의해야 꺼집니다. 자동 실행 때는 창 없이 트레이로 시작합니다(`ChainAlarm.exe --tray`).
- 이미 실행 중일 때 다시 실행하면 기존 창이 앞으로 나옵니다.
- 대기 중에는 다음 알람 시각까지 잠들어 있으므로 CPU를 거의 쓰지 않습니다.
- 응답하지 않은 알람은 10분 뒤 소리만 꺼지고 알람 창은 남습니다. 응답 없이 앱을 끝냈다면 12시간 안에 다시 실행할 때 다시 울립니다. PC가 꺼져 있었거나 절전 상태여서 놓친 알람은 알림과 창 위 안내줄로 알려 줍니다.

데이터는 `%APPDATA%\ChainAlarm\`에 저장됩니다(`data.json`, `state.json`, `sounds\`, `sound_order.json`, `settings.json`). 문제가 생기면 같은 폴더의 `error.log`(최대 1MB)를 확인하세요.

### 템플릿 종류
| 종류 | 시작 기준 |
|---|---|
| 일반 알람 | 지정한 요일·시각 (1회 또는 반복) |
| 정적 체인 | 지정한 요일·시각에 첫 알람이 울리고, 이어서 체인 알람이 울림 |
| 동적 체인 | 템플릿을 켠 순간부터 시작. 끝나면 자동으로 꺼짐 |

체인의 각 간격은 **바로 앞 알람이 울린 시각부터** 잽니다. 입력 예: `30m`, `1h30m`, `90s`, `1:30:00`
반복 체인을 회차 중간에 켜면 그 회차의 남은 알람은 울리지 않고 다음 회차부터 울립니다.

### 테스트와 빌드
```
cd pc
python -m unittest -v      # 테스트
build.bat                  # 테스트 후 dist\ChainAlarm.exe 생성 (PyInstaller 6.9 이상 필요)
```

### 앱 안 업데이트
설치된 앱이 실행될 때 최신 릴리스를 확인합니다. 새 버전이 있으면 메인 창 오른쪽 위에 [새 버전 ▶] 단추가 나오고, 눌러서 앱 안에서 업데이트할 수 있습니다(도움말 > 업데이트 확인으로 직접 확인할 수도 있습니다).
내려받은 파일은 크기와 해시(SHA-256)를 확인한 뒤 교체하고, 새 버전을 자동으로 다시 실행합니다.
배포 방법은 아래 "릴리스 절차"를 따르세요.

## Android 버전

### 설치
[Releases](https://github.com/IaraY6009/Chain-Alarm/releases)에서 `ChainAlarm.apk`를 내려받아 설치합니다. "출처를 알 수 없는 앱" 설치를 허용해야 합니다.
처음 실행할 때 **알림 권한**을 허용해야 알람 화면이 뜹니다. Android 14 이상에서는 **전체 화면 알림** 권한도 필요하며, 앱 화면 상단 안내에서 바로 설정할 수 있습니다.
Android 12(API 31~32)에서 **알람 및 리마인더** 권한을 끄면 알람이 몇 분 늦게 울리거나 "놓친 알람"으로 처리될 수 있습니다. 상단 안내에서 다시 켤 수 있습니다.
일부 제조사 기기(절전 기능이 강한 기기)는 앱을 강제로 종료할 수 있습니다. 알람이 울리지 않으면 설정에서 Chain Alarm의 **배터리 사용량 제한을 해제**하세요.

### 동작 방식
- **앱이 꺼져 있어도 울립니다.** 가장 가까운 알람 하나를 `AlarmManager.setAlarmClock`으로 예약합니다. 알람이 울리면 다음 알람을 다시 예약합니다.
- 재부팅, 시간 변경, 앱 업데이트 뒤에는 예약을 자동으로 다시 겁니다. 전원이 꺼져 있던 동안 지난 알람은 "놓친 알람" 알림으로 알려 줍니다.
- 알람이 울리면 잠금 화면 위에 알람 화면이 뜹니다. [완료]를 누르거나, 1~30분을 골라 [미루기]를 누를 수 있습니다. 알림의 버튼으로도 응답할 수 있습니다.
- 응답하지 않으면 10분 뒤 소리와 진동만 꺼지고, 알림과 알람 화면은 응답할 때까지 남습니다.
- 새 템플릿은 "저장하고 바로 켜기"가 기본입니다. 동적 체인은 켜는 순간 시작되므로 기본으로 꺼져 있습니다.
- 템플릿 JSON 형식은 PC 버전과 같습니다. 메뉴에서 가져오기와 내보내기를 할 수 있습니다.
- 앱 안 업데이트: 새 릴리스가 있으면 목록 위에 배너가 나옵니다. [업데이트]를 누르면 APK를 내려받아 해시·버전·서명을 확인한 뒤 시스템 설치 화면이 열리고, 사용자가 "설치"를 한 번 눌러야 합니다(Android 정책).

### 빌드
요구사항: Android SDK 35, JDK 17 이상(Android Studio의 JBR 사용 가능).
```
cd android
./gradlew testDebugUnitTest     # core 단위 테스트
./gradlew assembleRelease       # app/build/outputs/apk/release/app-release.apk
```
릴리스 서명에는 `android/keystore.properties`가 필요합니다(git에서 제외됨).
```
storeFile=C:/Users/<사용자>/.chainalarm/release.jks
storePassword=...
keyAlias=chainalarm
keyPassword=...
```
> **키스토어(`release.jks`)와 비밀번호를 반드시 백업하세요.** 키를 잃어버리면 이미 설치된 앱을 업데이트할 수 없고, 사용자가 앱을 지운 뒤 다시 설치해야 합니다.

## 릴리스 절차
두 앱은 모두 저장소의 **최신 릴리스(latest)** 만 보고, 그 릴리스에 자기 파일(`ChainAlarm.exe` 또는 `ChainAlarm.apk`)이 있고 태그 버전이 지금 버전보다 높을 때만 업데이트를 알립니다.
그래서 **바뀐 플랫폼의 파일만 올려도 됩니다.** 파일이 없는 쪽은 "업데이트 없음"으로 봅니다.

1. 올릴 플랫폼의 버전을 올립니다. 태그는 그 버전과 같아야 하고, 이전 릴리스 태그보다 높아야 합니다(예: PC만 v1.1.0으로 올렸다면 다음 Android 릴리스는 v1.1.1 이상). PC는 `pc/chainalarm/__init__.py`의 `__version__`, Android는 `android/app/build.gradle.kts`의 `versionName`과 `versionCode`(major·10000 + minor·100 + patch)입니다.
2. `pc\build.bat` 또는 `cd android && ./gradlew assembleRelease`로 빌드합니다.
3. 릴리스를 만듭니다. 두 플랫폼을 함께 올릴 때는 버전을 같게 맞춥니다.
```
# 둘 다
cp android/app/build/outputs/apk/release/app-release.apk ChainAlarm.apk
gh release create vX.Y.Z pc/dist/ChainAlarm.exe ChainAlarm.apk --title vX.Y.Z --notes "변경 내용"
# PC만
gh release create vX.Y.Z pc/dist/ChainAlarm.exe --title vX.Y.Z --notes "변경 내용"
```
주의: 한 플랫폼만 올린 릴리스가 최신이 되면, 그 전 릴리스에만 있던 다른 플랫폼 파일은 더 이상 업데이트 알림에 쓰이지 않습니다. 다른 플랫폼에 아직 사용자가 받지 않은 새 버전이 있다면 그 파일도 함께 올리세요.
