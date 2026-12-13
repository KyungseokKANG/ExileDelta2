# Exile Delta 2

**PoE2에서 Ctrl+C 한 번으로 PoB2 아이템 비교**

Path of Exile 2를 하다 보면 아이템을 주울 때마다 PoB를 켜서 붙여넣고 비교하는 일이 꽤 번거롭습니다.
그래서 게임 안에서 아이템에 `Ctrl+C`만 누르면 **내 캐릭터 기준 DPS · EHP · 최대 피격 변화가 바로 뜨는 프로그램**을 만들었습니다.

- 계산은 **Path of Building PoE2(PoB2) 원본 엔진**을 그대로 돌려서 합니다. PoB2에서 직접 비교한 값과 숫자가 같습니다.
- **한글 클라이언트**에서 복사한 아이템도 자동으로 영문으로 바꿔서 계산합니다.
- 무료이고, 소스 코드를 모두 공개했습니다.

**[다운로드 (최신 버전)](../../releases/latest)**

> For English speakers: a Windows tool for Path of Exile 2. Press `Ctrl+C` on an item in game and it shows how your DPS / EHP / max hit would change, using the real Path of Building (PoE2) engine. Works with the Korean client too.

---

## 주요 기능

### 1. Ctrl+C 한 번으로 아이템 비교 · 옵션별 분석

게임에서 아이템에 마우스를 올리고 `Ctrl+C`를 누르면 비교 창이 바로 뜹니다.

- 옵션은 **접두끼리, 접미끼리** 모아서 보여주고, 룬 · 영혼 핵(홈) 옵션과 훼손 옵션도 따로 표시합니다.
- 반지처럼 낄 자리가 두 곳이면 **자리마다 따로** 계산해서 보여줍니다.
- Full DPS, EHP, 최대 피격(물리 · 화염 · 냉기 · 번개 · 카오스) 변화가 한눈에 보입니다.
- **저항이 상한 밑으로 떨어지거나 힘 · 민첩 · 지능이 모자라면** 경고가 뜹니다.
- 옵션을 끄거나 수치를 바꾸거나, 타락 implicit · 훼손(심연) 옵션을 붙여 보면서 바로 다시 계산할 수 있습니다.
- **+ 옵션 검색** 으로 그 부위에 붙을 수 있는 옵션을 한글 · 영문으로 찾아서 붙여 볼 수 있습니다. 옵션마다 티어별 수치와 필요 레벨이 나옵니다.
- **"왜 이렇게 바뀌나?"** 버튼을 누르면 새 아이템이 주는 옵션과 빠지는 옵션이 한 줄마다 DPS · EHP에 얼마나 영향을 주는지 나눠서 보여줍니다.

### 2. 내 캐릭터 한눈에 보기

- PoB 코드 · 링크(pobb.in, poe.ninja, maxroll 등)나 pathofexile.com 계정 이름으로 캐릭터를 불러옵니다.
- 장비 · 플라스크를 하나씩 뺐을 때 DPS · EHP가 얼마나 줄어드는지, 즉 **장비별 기여도**를 보여줍니다.
- 위쪽 줄에서 캐릭터 레벨, 계산할 스킬, 스킬 파트, 단계 수, 토템 · 소환수 수를 PoB 사이드바처럼 바꿔 볼 수 있습니다.
- 정신력(Spirit), 편향(Deflection) 같은 PoE2 수치도 같이 보여줍니다.

### 3. 스킬 · 젬, 계산 설정

- 젬 레벨 +1 / -1, 퀄리티 +5를 했을 때 효과를 미리 계산해 줍니다.
- PoB2의 Configuration 탭과 같은 계산 설정을 한글로 바꿀 수 있습니다. 이 빌드에 관련된 항목만 보여 줍니다.

### 4. 패시브 트리 미리 찍어 보기

노드에 마우스를 올리면 **찍었을 때 DPS · EHP 변화**를 바로 계산합니다. 노드 검색은 한글 · 영문 둘 다 됩니다.

### 5. 목걸이 성유(정제된 감정) 미리 발라 보기

목걸이에 `Ctrl+C`를 하면 **+ 성유 옵션** 버튼이 생깁니다. 패시브 이름, 효과, 정제된 감정 이름으로 검색해서 발라 보고 바로 다시 계산합니다.

### 6. 경로석 비선호 옵션 경고

내 빌드로 돌기 싫은 경로석 옵션(예: 저항 최대치 감소, 회복 속도 감폭)을 미리 골라 두면, 경로석에 `Ctrl+C`를 했을 때 해당 옵션이 있는지 바로 알려줍니다.

### 7. 알아서 최신 상태 유지

켤 때마다 프로그램 업데이트, PoB2 엔진 새 버전, 번역 데이터를 확인합니다.
새 패치로 PoB2가 업데이트되면 **내 캐릭터로 먼저 계산이 잘 되는지 점검한 뒤에** 넘어갑니다.

---

## 설치

1. [Releases](../../releases/latest)에서 `ExileDelta2-버전.zip`을 받아 아무 폴더에 풉니다.
2. `ExileDelta2.exe`를 실행합니다.
   서명되지 않은 프로그램이라 Windows가 "PC 보호" 경고를 띄울 수 있습니다. **추가 정보 → 실행**을 누르면 됩니다.
3. 처음 켜면 두 가지를 자동으로 받습니다.
   - 이 저장소에 더 새 버전이 올라와 있으면 그 버전을 받고 다시 켜집니다.
   - 계산에 쓰는 PoB2 엔진을 PoB 공식 GitHub에서 받습니다. 처음 한 번만 받습니다.
4. `+ 캐릭터 가져오기`로 캐릭터를 등록합니다.
5. 게임은 **창 모드 전체 화면(Windowed Fullscreen)** 으로 설정해 주십시오. 그래야 비교 창이 게임 위에 보입니다.

PoE1용 [Exile Delta](https://github.com/KyungseokKANG/exile-delta)와 따로 설치되고, 설정 · 캐릭터도 따로 저장됩니다. 둘을 같이 켜 둬도 됩니다.

## 자주 묻는 질문

**Q. 계정이 정지되거나 하지는 않습니까?**
게임 파일이나 메모리를 건드리지 않습니다. 게임에서 원래 되는 `Ctrl+C`(아이템 텍스트 복사)를 읽어서 계산할 뿐입니다.

**Q. 개인 정보를 어디로 보냅니까?**
접속하는 곳은 pathofexile.com(캐릭터 정보), github.com(PoB2 엔진 · 프로그램 업데이트 · 번역 데이터), repoe-fork.github.io(옵션 데이터)뿐입니다.

---

## 업데이트는 어떻게 되나

프로그램을 켤 때마다 이 저장소의 최신 릴리스를 확인하고, 새 버전이 있으면 바뀐 내용을 보여 주면서 업데이트할지 물어봅니다.
업데이트할 때는 exe 전체가 아니라 `app-버전.zip`(프로그램 코드와 데이터, 1~2MB)만 받아서 `%LOCALAPPDATA%\ExileDelta2\app\버전\`에 풀고 다시 켭니다.
받은 파일의 지문(SHA-256)이 `manifest.json`과 다르면 설치하지 않고, 새 버전이 3번 연속 정상 시작을 못 하면 이전 버전으로 돌아갑니다.

| 파일 | 용도 |
|---|---|
| `ExileDelta2-버전.zip` | **처음 설치할 때 받는 파일입니다.** 안에 `ExileDelta2.exe` 하나가 들어 있습니다. |
| `app-버전.zip` | 업데이트할 때 프로그램이 알아서 받는 파일입니다. |
| `manifest.json` | 최신 버전 번호, 코드 파일 주소, 지문이 적혀 있습니다. |

## 파일이 어디 저장되나

- 설정, 등록한 캐릭터: `%APPDATA%\ExileDelta2\`
- PoB2 엔진, 받은 업데이트, 로그: `%LOCALAPPDATA%\ExileDelta2\`

## 어떻게 계산하나

PoB2는 화면을 그리는 실행기(C++)와 계산을 전부 담당하는 Lua 코드로 되어 있습니다.
이 프로그램은 PoB2 공식 릴리스의 Lua 코드를 [lupa](https://github.com/scoder/lupa)(LuaJIT)로 화면 없이 실행하고, PoB2 내부의 아이템 비교 · 계산 함수를 직접 호출합니다.
그래서 계산식을 따로 만들지 않고 PoB2와 같은 결과가 나오며, PoB2가 새 패치에 맞춰 업데이트되면 그 내용이 그대로 반영됩니다.

## 직접 빌드하기

```powershell
python -m pip install -r requirements.txt
python app\main.py                                          # 개발 모드로 바로 실행
powershell -ExecutionPolicy Bypass -File .\build.ps1 -NoRun  # dist\ExileDelta2.exe 만들기
```

- `app/`은 화면과 기능(PySide6), `app/pob/`은 PoB2 엔진 연결 부분입니다. 계산은 별도 프로세스에서 합니다.
- 옵션/번역 데이터(`data/*.json`)는 `build.ps1 -RefreshData`로 다시 만들 수 있습니다.

## 고마운 프로젝트들

- [Path of Building Community — PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) (MIT): DPS/EHP 계산은 전부 PoB2로 합니다. 프로그램에 넣어서 배포하지 않고, 실행할 때 공식 릴리스를 받아서 씁니다.
- [PobTools-zh](https://github.com/Hsiung-Shao/PobTools-zh): PoE2 게임 데이터에서 추출한 한글 옵션 · 패시브 · 이름 번역 (게임 번역 권리는 GGG)
- [poe2db](https://poe2db.tw/kr/): 1.0 신규 젬 등 아직 위 자료에 없는 젬 한글 이름 (게임 번역 권리는 GGG)
- [Exiled Exchange 2](https://github.com/Kvan7/Exiled-Exchange-2) (MIT): 한글 클라이언트 옵션 문장 · 아이템 이름 데이터
- [RePoE fork](https://repoe-fork.github.io/poe2/): PoE2 아이템 옵션 · 베이스 데이터
- [colding-poe-ko2en](https://github.com/chomg88/colding-poe-ko2en): 게임에서 뽑은 한↔영 이름 사전 — 레어 · 주얼의 생성 이름 한글화에 사용 (게임 번역 권리는 GGG)
- [PySide6](https://doc.qt.io/qtforpython/), [lupa](https://github.com/scoder/lupa), [requests](https://github.com/psf/requests)

## 라이선스

[MIT](LICENSE)입니다. 자유롭게 쓰고, 고치고, 배포하셔도 됩니다.

## 알림

**이 프로그램은 Grinding Gear Games와 관련이 없으며, Grinding Gear Games가 승인하거나 보증한 것이 아닌 개인이 만든 팬 도구입니다.**
Path of Exile 2와 관련 이름, 데이터의 권리는 Grinding Gear Games에 있습니다.

*This product isn't affiliated with or endorsed by Grinding Gear Games in any way.*
