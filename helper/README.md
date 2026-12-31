# 로블록스 도우미 코드

사용법은 [맨 앞 안내](../README.md)를 보세요. 여기는 코드로 직접 실행하거나 exe를 만드는 방법입니다. (윈도우, Python 3.12)

```bash
pip install numpy pillow winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams winrt-Windows.Globalization winrt-Windows.Foundation winrt-Windows.Foundation.Collections
python helper/app.py
```

exe 만들기 (저장소 맨 위 폴더에서):

```bash
pip install pyinstaller
python -m PyInstaller --onefile --noconsole --name RobloxHelper --paths helper --paths windows --collect-submodules winrt --collect-binaries winrt helper/app.py
```

| 파일 | 하는 일 |
|---|---|
| `app.py` | 창, 단축키, 기능 켜고 끄기 |
| `auto_fish.py` | 자동 낚시 |
| `reward_read.py` | 낚시 보상 이름과 개수 읽기 |
| `game.py` | 로블록스 창 화면 읽기, 키·마우스 입력 |
| `widgets.py` | 창의 색과 부품 |
