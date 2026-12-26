# C4の暫定回路・基板

`C4.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod` は [KiSwitch の固定リビジョン](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod) から無改変で取得。MITライセンスを選択し、LICENSE-KiSwitch-MITを同梱する。ソケットの実物・メーカー図面との照合は #53。

## 暫定基板を開く（DEV-002・004・010・011）

`mise run cad:c4-dpad` で共通設計のCADを生成してから `mise run pcb:draft` を実行する。`generated/pcb-draft/matrix-left.kicad_pro`・`matrix-right.kicad_pro` から同名の回路図と基板を開く。左右の電池・GNDは独立。**製造・発注・通電には使わない。**

- 基板外形、単3と手前の角軸受け2か所の切り欠き、右の球・センサー窓は筐体CADの基板断面を使用する。K3の位置決め穴はフットプリントで開ける。無通電治具のMX用角穴は転用しない。
- MX中心・角度と裏面のBMPは共通JSON、裏面のK3とJ201は `case.yaml` に従う。Torabo LP M/Lと同じくダイオードは裏面に置き、MXの端子1からカソードへ直結する。2層、線幅0.25 mm、ビア外径0.80 mm・穴径0.40 mmもM/Lを参照。
- 標準案の配線は `routes-left.json`・`routes-right.json` に保存する。ランドや外形が一致しなければ再利用しない。`pcb:draft` は生成済みの `generated/c4-dpad/keyboard-shape.json` を行列にも使う。表示名・表示倍率・画面校正・左右の使用間隔と回転だけの変更では標準案の配線を維持する（DEV-016）。設計を変更した保存案は配置までで、配線・DRCは別途必要。
- 回路図の全端子をKiCad XMLで照合する。標準案では配置済み部品のDRC・未配線と回路図との差分も検査する。左の十字キーは共通CADの接点中心に従い裏面のD23〜26を置き、U1.16から各アノードにROW4を配線する。単3の配線用BT1は左右に配置し、十字キー電極SW23〜26（左）のみ未配置。`report.json` と `*.drc.json` に残るこの差分は、基板上の未配線数には含まれない。D23〜26のカソードとCOL0〜3から電極への枝配線も未施工。実ラバーの接点径・形状・位置が確定するまで電極は下記の別出力でのみ検証する。

## 初号機の製造前確認（#53・#136）

**正式確定・発注・通電は別々に承認を受ける（DEV-002）。** `pcb:draft` の出力は発注用ではない。

**少数の初号基板を評価目的で作る場合**も、手元の部品・筐体で確認できる寸法と極性、BT1・電極を含む今回の実装範囲と配線、絶縁、製造側の加工条件を先に確定する。選んだ版のERC・DRC、回路図との一致、最終Gerberと穴データ（実装委託時はBOM・CPLも）を照合し、未検証の性能と受入項目を示して別途発注承認を得る。これは標準設計の現物合格や量産承認ではない。

- **BT1（左右）** は[単3端子のリード線](../docs/aa-contact-trial.md)を手はんだする2穴。線の太さ、穴径、端子保持、はんだ付け部の余裕、絶縁を確認する。
- **SW23〜26（左）** は部品ではなく基板上の電極。φ35×4 mm、中心半径8.8 mmの公称配置は維持し、[実ラバー](../docs/c4-dpad.md#組立と評価)の導電面の輪郭、各中心のずれ、押下・回転で動く範囲を既存資料で確定できない分だけ確認する。位置決め穴を使わない現案に、その穴径の追加採寸は不要。発注候補では実ラバーの導電域が両極に重なる位置と他の銅箔・穴からの離隔を確認する。該当する実基板がまだなければ、試験電極と枝配線を候補のまま評価し、実ラバーでの閉成抵抗・開放・復帰は基板到着後に判定する。未確認のまま標準には移さない。[ENIG](https://jlcpcb.com/help/article/jlcpcb-surface-finish)は薄い置換金であり、仕上げ名だけでは繰り返し接触の耐久性を判定できない。
- **右J201** は配置済みだが、[両端の端末仕様・6線・着脱経路](paw-right.md)は別判定。実モジュールの品番を先に確認し、端末寸法が両端で同じとは仮定しない。

[切削ルーター](https://jlcpcb.com/blog/pcb-board-outline)で直角の内隅は作れない。単3・角軸受けと右センサー窓の内角Rは、位置確認板・PCBとも `case.yaml` の `pcb_cut_radius_mm`（仮のR0.4 mm）を使う。手前の受け幅は5.2 mm、切り欠き幅は6.2 mm。両者の隅を同じRにして片側0.5 mmの余裕を確保する。**切り欠きのない旧輪郭の基板は使えない。** この2か所でXY方向に各0.45 mm（登録ずれ0.15＋造形・輪郭差0.30）を加えた検査は仮定であり、全周や実機の公差を保証しない。JLCPCBの公表最小内角R0.4 mm（推奨R0.5〜1.0 mm）には一致するが、発注時の加工条件・輪郭公差と、端子支持部を含む鉛直着脱は別途照合する。

### BT1のリード線

- `C4:AA_Wire` の1番をBAT+からU1.25へ、2番をBAT_NEGから左SW101.1／右SW201.3へ配線する。裏面シルクの＋が正極、−が負極。負極をGNDに直結しない。
- 電池姿勢と[端子の寸法](../design/aa-contact-test.yaml)からCADが出す `placement.bt1.pads_xy_mm` を正極、負極の順で使う。基板の再読込時に座標、穴径、ランド径、ペーストなし、位置CSV除外を照合する。はんだ付けした端子は基板と一緒に着脱する（REQ-019）。

### 調達と実装の分け方（左右1組）

Torabo LP M/Lと共通のSOD-123、K3、FPCコネクタを候補とする。下表は分担案で、購入品番・在庫や実装サービスの確約ではない。

| 対象 | 数量（左＋右） | 取付・照合 |
|---|---|---|
| D1〜D26／D1〜D21 | 26＋21 | 裏、SOD-123。帯側を1（K）へ。`D_Small` は型番ではなく、電気仕様と品番が必要 |
| SW101／SW201 | 1＋1 | 裏、K3-1280S-F1候補。レバー・端子向きと定格を確認 |
| J201 | 0＋1 | 裏、GT-F0501SR10-06S1101候補。下接点・固定脚・端子1の向きを確認 |
| MXホットスワップソケット | 22＋21 | 裏、外注候補。LPのChoc用ではなくMX用。表側のキー中心を裏の吸着点に使わない |
| U1と端子列 | 1＋1 | 各BMP Boostに13極コンスルーを2列。キャリア裏から着脱し、キャリアへ直付けしない |
| 別途組み込むもの | 左右各1組の単3端子と各2本の被覆より線、左ラバー、右PAW3222モジュールとケーブル | 実物・支給品を確認。MXスイッチ43個はソケットに挿す。SW23〜26用のスイッチは購入しない |

### JLCPCBに渡す前に

1. 正式候補で未配置・回路図差分・未配線をなくし、ERC・DRC、3D干渉を確認する。**初号の少数評価では、コンスルー穴の全数保証を発注条件から外す。** Torabo Tsuki LP M/Lの左右と同じφ0.85 mm、板厚1.6 mm、13極×2列（ピッチ2.54 mm、列間15.24 mm）を維持する。穴径・板厚と嵌合・導通は[受入時](#初号基板の受入)に確認する。

   [MAC8 XB-3-2.5候補](https://www.mac8sdk.co.jp/uploads/entry_meta/file_value/1117/mac8_2022r103_jp-xb.pdf)の接触側は完成径φ0.80〜0.90 mm、板厚0.8〜1.6 mm。[JLCPCBの標準公差](https://jlcpcb.com/capabilities/pcb-capabilities)での範囲はφ0.77〜0.98 mm、板厚1.44〜1.76 mm。2層に圧入穴±0.05 mmは見込まない。[穴内壁](https://akizukidenshi.com/goodsaffix/xb.pdf#page=3)は裸銅不可。銅20 µm以上に、ニッケル3 µm以上＋金0.05 µm以上、または6:4共晶はんだ3 µm以上が必要。穴めっきの平均18 µm、ENIGの呼称、嵌合・導通の合格からは内壁の下限を判定できない。完成径・板厚・内壁めっきの適合確認は標準採用前に残す。

2. [基板のみ](https://jlcpcb.com/help/article/how-to-generate-gerber-and-drill-files-in-kicad-9)なら左右別々に両面の銅・マスク・シルクとEdge.Cuts、同じ原点のExcellon（PTH／NPTH別）をZIPにまとめる。外形・窓・穴と電極露出を製造プレビューで照合する。部品は別途調達し、手実装する。
3. MXソケットの2種類のNPTHの間には公称約0.44 mmしか残らない。JLCPCBの「Pad Hole-to-Hole ≥0.45 mm」が銅のないNPTHの組にも適用されるか、発注前に確認する。[ソケット候補の推奨穴径](https://www.kailhswitch.com/Content/upload/pdf/202215927/CPG151101S11-16.pdf#page=9)を外してまで穴を狭めない。
4. SMT外注なら両面ペーストを加える。上表の最初の4行（左49点・右44点、すべて裏面）を候補に、外注する部品だけで[BOM](https://jlcpcb.com/help/article/bill-of-materials-for-pcb-assembly)（参照番号・値・パッケージ・メーカー品番）と[CPL](https://jlcpcb.com/help/article/pick-place-file-for-pcb-assembly)（参照番号・中心座標mm・面・回転角）を揃える。部品照合結果と実装プレビューで中心・面・極性・回転を確認し、手実装分は両方から外す。MXは同じ型番表記でもKailh（C5156480）とHanElectricity（C41430893）を区別する。部品変更時はソケットの突起2本と穴、端子2本とランドの重なりを全43か所で再確認し、吸着位置と角度を照合する。ダイオードだけを外注するなら、BOMとCPLに残すのは左D1〜26、右D1〜21。

生成時のGerber・穴・BOM・位置CSVは一時照合後に破棄する。回路図BOMは電極SW23〜26を除き、手はんだ用BT1を含む。位置CSVはMXとBT1を除くKiCad原点・角度（mm、Y反転）。どちらも外注へそのまま渡さない。

配線済みの `report.json` では左右別に `sides.<side>.export_review` を参照する。`closest_npth` はExcellonの丸め後の穴中心・径から求めた最小縁間と該当する1組（mm）。加工公差は含まない。`bottom_parts` は裏面ペーストと部品表を照合した実装候補で、上面視の基板座標（mm、下向きが＋Y）で1番パッドの位置・信号とKiCadの角度を示す。MXはソケットの2穴の中点、他はフットプリント原点。吸着位置と実装機の角度は未確定のため、CPLには使わない。

### 初号基板の受入

- 電池・USBを外し、左右のU1の完成穴径・板厚、穴の詰まりや損傷を確認する。コンスルー2列の向きと接触側を確認して挿し、浮き・がた・異常な抵抗があれば無理に押し込まない。同じ穴の挿抜は50回以下。
- 左右それぞれでBMP側と基板側の対応する26極の導通を測る。規格外の寸法、接触不良や回路図にない短絡があれば通電せず切り分ける。未測定の項目は合格にしない。
- MX穴間の加工状態、電池端子の嵌合・極性・絶縁、FPCの導通と電極の接触を確認する。USB・BLE・全47入力・消費電流・復帰動作は組立後、別途通電承認を得て評価する。

## 十字キー電極の机上検証（#110・#53）

標準案で上記の `mise run pcb:draft` を実行後、`sh scripts/kicad-probe.sh --dpad-trial` で `generated/dpad-pcb-trial/` に左基板の電極試験案を生成する。標準配置のCIでは `dpad-pcb-trial-not-for-manufacture` として取得できる。標準基板やPagesには追加せず、製造ファイルも保存しない。

- 写真推定の導電径約5 mmに対し、外接径4.5 mmの櫛形を4つ置く。3.6×2.7 mm、指0.45 mm・間隔0.30 mm。表面銅・マスク開口のみでペースト・接点内の穴なし。公称位置で写真推定の導電円内に入り、外周に0.25 mmの公称余裕を持つ。次項の比較条件で見込む接点中心の移動上限は、この公称余裕を超える。全姿勢で導電面が櫛全体を覆う保証はなく、両極に届くかは別の判定。[N&Hの設計ガイド](https://www.nh-technology.de/download/Design-Guide-Silicone-Rubber-Keypad.pdf#page=15)の櫛形のみを参考にした。同資料の電極寸法（ゴム接点より各方向0.5 mm以上大きく）は採用していない。実ラバーの位置・圧力・閉成量とメーカーの表面仕上げを別途確認する。推定のφ5 mm全面が導電円なら、中心が0.52 mmずれても、中央の2本の指はそれぞれ中心から半径1.17 mm以内の2.00×0.45 mmがその円と重なる。この平面上の重なりは、押圧下の実接触面積や閉成抵抗ではない。
- #136 の比較では、CAD試験のXYずれと回転による接点中心の移動上限を推定導電半径から引き、全姿勢に共通する内側の円を求める。再読込した基板で各極の銅箔とこの円の重なり面積を出し、片極でも重ならなければ試験を止める。
- 電極間にレジストの段差を残さないよう、試験左では各方向の2極をまとめて表面レジストにφ6.70 mmの円形開口を設ける。[設計例](https://www.luphitech.com/news/how-to-design-a-custom-silicone-rubber-keypad-1/)の0.20 mmを比較の目安に、推定導電半径に移動上限を足した円から開口縁までの余裕を検査する。ENIGを評価候補とし、実ラバーの変形、閉成抵抗、摩耗は現物で判定する。
- 共通開口の許可はこの試験部品に限定する。両極の引出線は一部露出するため、開口全体にビアの穴・銅箔、他の穴・表面パッド、両極以外の表面配線が入らないことを再読込後に検査する。F.MaskのGerberでも各方向に円形開口が1つだけあり、中心と径が基板データに一致することを確認する。
- 標準版に表面の電極と枝配線のみ追加する。D23〜26のKから接点1、接点2からCOL0〜3（上・下・左・右）。割当は[ZMK](../firmware/README.md)と同じ `matrix.json` を使用する。試験案のDRC 0件は導通・非押下時絶縁・仕上げ・反転保持の実機合格ではない。

## BMP Boost・電源・PAW3222の回路候補

KiCadが読み取った全端子の接続を照合し、回路図のERCでエラーがあれば生成を停止する。マトリクスの行・列と右センサーのGPIOは `design/electronics.yaml` の候補を使用。図中の `PWR_FLAG` は受動ピンの電池正極とスイッチ経由のGNDが給電元であることをERCに示すだけで、USB給電制御やセンサー電圧の保証ではない。

- BMP Boost：公式の[シンボル](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/BMP-Boost.kicad_sym)と[Pro Micro互換フットプリント](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/BMP-Boost-pm-compatible.kicad_mod)をMITで改変（LICENSE-BMP-MIT同梱）。部品面からUSB端を上に見た番号と2.54 mmピッチを維持する。Torabo LPの実装用フットプリントとはBAT/BOOTの採番を混用しない。裏面実装時はKiCadで面を反転し、パッド番号を手で反転しない。USBとアンテナまわりは現物・筐体と別途確認する。
- BMP端子：公式互換品のランド幅1.55 mmでは後端の銅箔離隔が0.495 mmで、基準0.50 mmを下回る。LP M/Lのランド幅1.20 mmを参考に、C4は穴径0.85 mmと端子位置を維持し、ランド幅を暫定1.45 mmとする（公称環状幅0.30 mm、端面離隔0.545 mm）。
- [BMPの端子表](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/README.md#L28-L45)ではGPIOだが、[nRF52840](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/pin.html)では左右COL3・COL5（P0.10・P0.09）はNFC、右SCLK（P0.18）はRESETと兼用。実装するBMPの出荷設定・ブートローダでGPIOとして使えることを確認する。試験用FWでこれらの永続設定を決め打ちしない。
- 電源：単3正極はBAT+、負極（BAT_NEG）はGNDから絶縁する。[Torabo LP M](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/M-size/torabo-tsuki-lp-M.kicad_pcb)・[L](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/L-size/torabo-tsuki-lp-L.kicad_pcb)と同じGND共通の2位置SPDTで、ONは電池負極を接地してBOOTを開放、OFFは電池負極を切り離してBOOTを接地する。USBはBMP上のポートのみ。
- スイッチ：左右で外側端子の接続を入れ替える。[K3-1280S-F1図面](https://img.iceasy.com/product/product/files/202108/123CC646CF72A23B462032535BCF4159.pdf)に基づく独自フットプリントはレバーを上にした部品面視で左から1/2/3。現物の向き・定格は未確定。
- PAW3222：右FPC回路と候補フットプリントは [paw-right.md](paw-right.md) を参照。端部の向き・ラッチの操作空間・給電条件は現物確認が必要。BMPのVCCをセンサーの3.3 V入力とみなさない。

### アンテナの仮領域（REQ-002・REQ-023、#137）

BMPのルール領域は両面のベタ禁止で、配線・ランドの禁止ではない。`report.json` の `provisional_antenna_copper` は保存後の基板でこの領域と重なるランドとネット別の配線区間・ビアの合計を示す（未配線の保存案では後者は `null`）。DRCの違反数でもRFの合否でもない。実装するBMPの版・アンテナ位置・離隔条件と照合し、承認後に筐体内で左右間・ホスト間のBLE接続と再接続を確認するまで保留。

### USB給電と電池の確認（REQ-025・HW-011、#138）

[Torabo LPの操作](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/build-guide.md#電源の説明)と同じく、ONで通常動作、OFFで電源が落ちた状態からUSBを接続するとブートローダが起動する。OFFでもUSB給電と単3正極→U1.25の接続は切れない。USB給電を保ったままでのブート切替は未確認。

[BMP Boostの公開資料](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/README.md)からは内部のUSB優先・逆流防止を確認できない。KiCad XMLでは単3・BOOT・GND・右J201の全接続先と、U1.21（VCC）・24（5V）がそれぞれ単独であることを検査する。左右の基板にはBT1を配置し、正極からU1.25、負極から電源スイッチへ配線する。実端子・リードを含む導通と絶縁、BMP内部の動作は実物で確認する。

- 無通電で端子の極性・絶縁、スイッチ各位置の導通を実物と照合する。逆向きのダミーで両極が接触する場合は、BMPを含む回路の逆接保護を仕様で確認する（REQ-039）。実電池の逆挿しでは試験しない。
- **別途通電承認後**、左右各々で電池なしのUSB起動と、一次電池の代わりに絶縁・電流制限付き双方向電池模擬器を使った電源切替を確認する。USB先・電池先の両方、抜去と電池低下時のUSB挿入を含める。USB接続中の電池消費・電池側への充電、電池駆動中のVBUSへの逆給電、意図しない停止を区別し、測定限界・実部品仕様とともに記録する。USB認識だけでは合格にならない。

正式な回路・部品・基板の確定は #53、筐体の物理評価は #52。
