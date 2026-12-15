# C4の暫定回路・基板

`C4.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod` は [KiSwitch の固定リビジョン](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod) から無改変で取得。MITライセンスを選択し、LICENSE-KiSwitch-MITを同梱する。ソケットの実物・メーカー図面との照合は #53。

## 暫定基板を開く（DEV-002・004・010・011）

`mise run cad:c4-dpad` で共通設計のCADを生成してから `mise run pcb:draft` を実行する。`generated/pcb-draft/matrix-left.kicad_pro`・`matrix-right.kicad_pro` から同名の回路図と基板を開く。左右の電池・GNDは独立。**製造・発注・通電には使わない。**

- 基板外形、単3切り欠き、右の球・センサー窓は筐体CADの基板断面を使用する。K3の位置決め穴はフットプリントで開ける。無通電治具のMX用角穴は転用しない。
- MX中心・角度と裏面のBMPは共通JSON、裏面K3と表面J201は `case.yaml` に従う。Torabo LP M/Lと同じくダイオードは裏面に置き、MXの端子1からカソードへ直結する。2層、線幅0.25 mm、ビア外径0.80 mm・穴径0.40 mmもM/Lを参照。
- 標準案の配線は `routes-left.json`・`routes-right.json` に保存する。ランドや外形が一致しなければ再利用しない。`pcb:draft` は生成済みの `generated/c4-dpad/keyboard-shape.json` を行列にも使う。表示名・表示倍率・画面校正・左右の使用間隔と回転だけの変更では標準案の配線を維持する（DEV-016）。設計を変更した保存案は配置までで、配線・DRCは別途必要。
- 回路図の全端子をKiCad XMLで照合する。標準案では配置済み部品のDRC・未配線と回路図との差分も検査する。左の十字キーは共通CADの接点中心に従い裏面のD23〜26を置き、U1.16から各アノードにROW4を配線する。単3接点BT1（左右）と十字キー電極SW23〜26（左）は未配置。`report.json` と `*.drc.json` に残るこの差分は、基板上の未配線数には含まれない。D23〜26のカソードとCOL0〜3から電極への枝配線も未施工。実ラバーの接点径・形状・位置が確定するまで電極は下記の別出力でのみ検証する。

配線済みの案は、ERC・DRC後に実基板のGerber、ドリル、回路図BOM、実装位置CSVを一時生成し、銅箔ランド・マスク開口・ペーストの面、めっき穴と非めっき穴別の座標・穴数、部品表と未配置差分、実装位置・角度を照合して破棄する（#136）。位置はKiCadの原点・角度、mm、Y反転。MXは表のキー中心と裏のソケット実装位置が異なるため、裏面ランド・ペーストを確認し、位置CSVから除外する。BOMには未配置品や基板上の電極も載る。外注前には実部品の採用、ソケットの吸着位置・回転と製造プレビューの確認が別途必要。

## 十字キー電極の机上検証（#110・#53）

標準案で上記の `mise run pcb:draft` を実行後、`sh scripts/kicad-probe.sh --dpad-trial` で `generated/dpad-pcb-trial/` に左基板の電極試験案を生成する。標準基板やPagesには追加せず、製造ファイルも保存しない。

- 写真推定の導電径約5 mmに対し、外接径4.5 mmの櫛形を4つ置く。3.6×2.7 mm、指0.45 mm・間隔0.30 mm。表面銅・マスク開口のみでペースト・接点内の穴なし。公称位置で写真推定の導電円内に入り、外周に0.25 mmの公称余裕を持つ比較案であり、写真の寸法や仕上げ・接触抵抗を確定しない。[N&Hの設計ガイド](https://www.nh-technology.de/download/Design-Guide-Silicone-Rubber-Keypad.pdf#page=15)の櫛形を参考に、実ラバーの位置・圧力・閉成量とメーカーの表面仕上げを別途確認する。
- #136 の比較条件として、推定径とCAD試験のXY各軸ずれ・回転ずれを包含する円を使う。再読込した基板で、円とビア穴・外周銅箔、他の穴・表面パッド・異ネット表面配線の干渉を拒否する。同じネットの引出線は対象外。実ラバーの変形・移動範囲は実測が必要。
- 標準版に表面の電極と枝配線のみ追加する。D23〜26のKから接点1、接点2からCOL0〜3（上・下・左・右）。割当は[ZMK](../firmware/README.md)と同じ `matrix.json` を使用する。試験案のDRC 0件は導通・非押下時絶縁・仕上げ・反転保持の実機合格ではない。

## BMP Boost・電源・PAW3222の回路候補

KiCadが読み取った全端子の接続を照合し、回路図のERCでエラーがあれば生成を停止する。マトリクスの行・列と右センサーのGPIOは `design/electronics.yaml` の候補を使用。図中の `PWR_FLAG` は受動ピンの電池正極とスイッチ経由のGNDが給電元であることをERCに示すだけで、USB給電制御やセンサー電圧の保証ではない。

- BMP Boost：公式の[シンボル](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/BMP-Boost.kicad_sym)と[Pro Micro互換フットプリント](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/BMP-Boost-pm-compatible.kicad_mod)をMITで改変（LICENSE-BMP-MIT同梱）。部品面からUSB端を上に見た番号と2.54 mmピッチを維持する。Torabo LPの実装用フットプリントとはBAT/BOOTの採番を混用しない。裏面実装時はKiCadで面を反転し、パッド番号を手で反転しない。USBとアンテナまわりは現物・筐体と別途確認する。
- BMP端子：公式互換品のランド幅1.55 mmでは後端の銅箔離隔が0.495 mmで、基準0.50 mmを下回る。LP M/Lのランド幅1.20 mmを参考に、C4は穴径0.85 mmと端子位置を維持し、ランド幅を暫定1.45 mmとする（公称環状幅0.30 mm、端面離隔0.545 mm）。着脱時の保持・穴仕上がり・めっき公差は要確認。
- [BMPの端子表](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/README.md#L28-L45)ではGPIOだが、[nRF52840](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/pin.html)では左右COL3・COL5（P0.10・P0.09）はNFC、右SCLK（P0.18）はRESETと兼用。実装するBMPの出荷設定・ブートローダでGPIOとして使えることを確認する。試験用FWでこれらの永続設定を決め打ちしない。
- 電源：単3正極はBAT+、負極（BAT_NEG）はGNDから絶縁する。[Torabo LP M](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/M-size/torabo-tsuki-lp-M.kicad_pcb)・[L](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/L-size/torabo-tsuki-lp-L.kicad_pcb)と同じGND共通の2位置SPDTで、ONは電池負極を接地してBOOTを開放、OFFは電池負極を切り離してBOOTを接地する。USBはBMP上のポートのみ。
- スイッチ：左右で外側端子の接続を入れ替える。[K3-1280S-F1図面](https://img.iceasy.com/product/product/files/202108/123CC646CF72A23B462032535BCF4159.pdf)に基づく独自フットプリントはレバーを上にした部品面視で左から1/2/3。現物の向き・定格は未確定。
- PAW3222：右FPC回路と候補フットプリントは [paw-right.md](paw-right.md) を参照。端部の向き・ラッチの操作空間・給電条件は現物確認が必要。BMPのVCCをセンサーの3.3 V入力とみなさない。

### アンテナの仮領域（REQ-002・REQ-023、#137）

BMPのルール領域は両面のベタ禁止で、配線・ランドの禁止ではない。`report.json` の `provisional_antenna_copper` は保存後の基板でこの領域と重なるランドとネット別の配線区間・ビアの合計を示す（未配線の保存案では後者は `null`）。DRCの違反数でもRFの合否でもない。実装するBMPの版・アンテナ位置・離隔条件と照合し、承認後に筐体内で左右間・ホスト間のBLE接続と再接続を確認するまで保留。

### USB給電と電池の確認（REQ-025・HW-011、#138）

[Torabo LPの操作](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/build-guide.md#電源の説明)と同じく、ONで通常動作、OFFで電源が落ちた状態からUSBを接続するとブートローダが起動する。OFFでもUSB給電と単3正極→U1.25の接続は切れない。USB給電を保ったままでのブート切替は未確認。

[BMP Boostの公開資料](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/README.md)からは内部のUSB優先・逆流防止を確認できない。KiCad XMLでは単3・BOOT・GND・右J201の全接続先と、U1.21（VCC）・24（5V）がそれぞれ単独であることを検査する。これはキャリアの回路図の検査であり、BT1未配置の基板では電池までの導通・絶縁を検証できない。BMP内部も対象外。

- 無通電で端子の極性・逆挿入防止・絶縁、スイッチ各位置の導通を実物と照合する。
- **別途通電承認後**、左右各々で電池なしのUSB起動と、一次電池の代わりに絶縁・電流制限付き双方向電池模擬器を使った電源切替を確認する。USB先・電池先の両方、抜去と電池低下時のUSB挿入を含める。USB接続中の電池消費・電池側への充電、電池駆動中のVBUSへの逆給電、意図しない停止を区別し、測定限界・実部品仕様とともに記録する。USB認識だけでは合格にならない。

正式な回路・部品・基板の確定は #53、筐体の物理評価は #52。
