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

데이터는 `%APPDATA%\ChainAlarm\`에 저장됩니다(`data.json`, `state.json`, `sounds\`).

### 템플릿 종류
| 종류 | 시작 기준 |
|---|---|
| 일반 알람 | 지정한 요일·시각 (1회 또는 반복) |
| 정적 체인 | 지정한 요일·시각에 첫 알람이 울리고, 이어서 체인 알람이 울림 |
| 동적 체인 | 템플릿을 켠 순간부터 시작. 끝나면 자동으로 꺼짐 |

체인의 각 간격은 **바로 앞 알람이 울린 시각부터** 잽니다. 입력 예: `30m`, `1h30m`, `90s`, `1:30:00`

### 테스트와 빌드
```
cd pc
python -m unittest -v      # 테스트
build.bat                  # 테스트 후 dist\ChainAlarm.exe 생성 (PyInstaller 필요)
```

### 릴리스(업데이트 배포) 절차
1. `pc/chainalarm/__init__.py`의 `__version__`을 올립니다. 예: `1.0.1`
2. `build.bat`을 실행합니다.
3. `gh release create v1.0.1 pc/dist/ChainAlarm.exe --title v1.0.1 --notes "변경 내용"`

설치된 앱이 실행될 때 최신 릴리스를 확인합니다. 새 버전이 있으면 메뉴 9번으로 앱 안에서 업데이트할 수 있습니다.
Android 버전이 생기면 같은 릴리스에 `ChainAlarm.apk`를 함께 올립니다.
