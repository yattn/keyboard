# C4の暫定回路図と参照フットプリント

`C4.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod` は [KiSwitch の固定リビジョン](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod) から無改変で取得。MITライセンスを選択し、LICENSE-KiSwitch-MITを同梱する。ソケットの実物・メーカー図面との照合は #53。

`mise run pcb:draft` は `generated/pcb-draft/` に左右各1枚の統合回路図（`matrix-left.kicad_sch` と `matrix-right.kicad_sch`）、そのKiCad XMLネットリスト、MX・ダイオード・右のJ201を載せた仮PCBを生成する。J201の座標は筐体CADと同じ `design/case.yaml` が正本。左右は独立した回路で、電池やGNDを共有しない。十字キー4方向は論理入力であり、接点位置は未定。製造・通電には使わない。

## BMP Boost・電源・PAW3222の回路候補

KiCadが読み取った全端子の接続を照合し、回路図のERCでエラーがあれば生成を停止する。マトリクスの行・列と右センサーのGPIOは `design/electronics.yaml` の候補を使用。図中の `PWR_FLAG` は受動ピンの電池正極とスイッチ経由のGNDが給電元であることをERCに示すだけで、USB給電制御やセンサー電圧の保証ではない。

- BMP Boost：公式の[シンボル](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/BMP-Boost.kicad_sym)と[Pro Micro互換フットプリント](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/BMP-Boost-pm-compatible.kicad_mod)をMITで改変（LICENSE-BMP-MIT同梱）。部品面からUSB端を上に見た番号と2.54 mmピッチを維持する。Torabo LPの実装用フットプリントとはBAT/BOOTの採番を混用しない。裏面実装時はKiCadで面を反転し、パッド番号を手で反転しない。USBとアンテナまわりは現物・筐体と別途確認する。
- 電源：単3正極はBAT+、負極（BAT_NEG）はGNDから絶縁する。[Torabo LP M](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/M-size/torabo-tsuki-lp-M.kicad_pcb)・[L](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/L-size/torabo-tsuki-lp-L.kicad_pcb)と同じGND共通の2位置SPDTで、ONは電池負極を接地してBOOTを開放、OFFは電池負極を切り離してBOOTを接地する。USBはBMP上のポートのみ。
- スイッチ：左右で外側端子の接続を入れ替える。[K3-1280S-F1図面](https://img.iceasy.com/product/product/files/202108/123CC646CF72A23B462032535BCF4159.pdf)に基づく独自フットプリントはレバーを上にした部品面視で左から1/2/3。現物の向き・定格は未確定。
- PAW3222：右FPC回路と候補フットプリントは [paw-right.md](paw-right.md) を参照。端部の向き・ラッチの操作空間・給電条件は現物確認が必要。BMPのVCCをセンサーの3.3 V入力とみなさない。

### USB給電と電池の確認（REQ-025・HW-011）

[Torabo LPの操作](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/build-guide.md#電源の説明)と同じく、ONで通常動作、OFFで電源が落ちた状態からUSBを接続するとブートローダが起動する。OFFでもUSB給電は遮断しない。USB給電を保ったままでのブート切替は未確認。

[BMP Boostの公開資料](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/README.md)からは内部のUSB優先・逆流防止を確認できない。採用時は左右とも、電池なしのUSB起動、USB給電中の電池電流（消費側・充電側を別々に）、電池駆動中のUSB VBUSへの逆給電、電池の逆挿入・絶縁を確認する。USB認識だけでは電池が使われていない証拠にならない。

正式な回路・部品の確定、実基板のERC/DRC・外形・配線は #53、筐体の物理評価は #52。
