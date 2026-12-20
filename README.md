# Chain Alarm

연결된 알람(체인)을 템플릿으로 관리하는 알람 앱. PC(Windows 콘솔, Python)와 Android(Kotlin) 버전이 있습니다.

- 요구사항: [Chain Alarm.md](Chain%20Alarm.md), [read.md](read.md)
- 설계: [docs/superpowers/specs/2026-12-20-chain-alarm-design.md](docs/superpowers/specs/2026-12-20-chain-alarm-design.md) (JSON 형식은 §6)

## PC 버전

### 실행
- 배포판: [Releases](https://github.com/IaraY6009/Chain-Alarm/releases)에서 `ChainAlarm.exe`를 내려받아 실행합니다. Python을 설치할 필요가 없습니다.
- 소스로 실행: `cd pc && python -m chainalarm` (Python 3.13)

창이 열려 있어야 알람이 울립니다. 최소화해 두세요.
대기 중에는 다음 알람 시각까지 잠들어 있으므로 CPU를 거의 쓰지 않습니다.
한 번에 하나만 실행됩니다(두 번 실행하면 안내 후 닫힘).
응답하지 않은 알람은 10분 뒤 소리만 꺼지고 화면에 남습니다. 응답 없이 앱을 닫았다면 12시간 안에 다시 실행할 때 다시 울립니다.

데이터는 `%APPDATA%\ChainAlarm\`에 저장됩니다(`data.json`, `state.json`, `sounds\`).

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
설치된 앱이 실행될 때 최신 릴리스를 확인합니다. 새 버전이 있으면 메뉴 9번으로 앱 안에서 업데이트할 수 있습니다.
내려받은 파일은 크기와 해시(SHA-256)를 확인한 뒤 교체하고, 새 버전을 자동으로 다시 실행합니다.
배포 방법은 아래 "릴리스 절차"를 따르세요(PC와 Android를 같은 태그로 올립니다).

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

## 릴리스 절차 (PC와 Android 공통)
1. 버전을 올립니다. PC는 `pc/chainalarm/__init__.py`의 `__version__`, Android는 `android/app/build.gradle.kts`의 `versionName`과 `versionCode`(major·10000 + minor·100 + patch)입니다.
2. `pc\build.bat`과 `cd android && ./gradlew assembleRelease`로 빌드합니다.
3. 두 파일을 같은 태그로 올립니다.
```
cp android/app/build/outputs/apk/release/app-release.apk ChainAlarm.apk
gh release create vX.Y.Z pc/dist/ChainAlarm.exe ChainAlarm.apk --title vX.Y.Z --notes "변경 내용"
```
