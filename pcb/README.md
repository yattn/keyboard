# C4の暫定回路図と参照フットプリント

`C4.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod` は [KiSwitch の固定リビジョン](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod) から無改変で取得。MITライセンスを選択し、LICENSE-KiSwitch-MITを同梱する。ソケットの実物・メーカー図面との照合は #53。

`mise run pcb:draft` は `generated/pcb-draft/` に左右各1枚の統合回路図（`matrix-left.kicad_sch` と `matrix-right.kicad_sch`）、そのKiCad XMLネットリスト、MXとダイオードだけの仮配置を生成する。左右は独立した回路で、電池やGNDを共有しない。十字キー4方向は論理入力であり、接点位置は未定。製造・通電には使わない。

## BMP Boost・電源・PAW3222の回路候補

KiCadが読み取った全端子の接続を照合し、回路図のERCでエラーがあれば生成を停止する。マトリクスの行・列と右センサーのGPIOは `design/electronics.yaml` の候補を使用。図中の `PWR_FLAG` は受動ピンの電池正極とスイッチ経由のGNDが給電元であることをERCに示すだけで、USB給電制御やセンサー電圧の保証ではない。

- BMP Boost：公式の[シンボル](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/BMP-Boost.kicad_sym)と[Pro Micro互換フットプリント](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/BMP-Boost-pm-compatible.kicad_mod)をMITで改変（LICENSE-BMP-MIT同梱）。部品面からUSB端を上に見た番号と2.54 mmピッチを維持する。Torabo LPの実装用フットプリントとはBAT/BOOTの採番を混用しない。裏面実装時はKiCadで面を反転し、パッド番号を手で反転しない。USBとアンテナまわりは現物・筐体と別途確認する。
- 電源：単3正極はBAT+、負極（BAT_NEG）はGNDから絶縁する。[Torabo LP M/L](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/tree/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb)と同じくGND共通の2位置SPDTで、ONは負極を接地、OFFは電池を切り離してBOOTを接地。OFFのままUSBから新規給電するとブートローダに入る方式であり、全電源遮断ではない。USBはBMP上のポートのみ。USB単独起動・電池併用時の電池電流と逆給電、端子・絶縁・逆挿入対策は採用品で確認する（REQ-025）。
- スイッチ：左右で外側端子の接続を入れ替える。[K3-1280S-F1図面](https://img.iceasy.com/product/product/files/202108/123CC646CF72A23B462032535BCF4159.pdf)に基づく独自フットプリントはレバーを上にした部品面視で左から1/2/3。現物の向き・定格は未確定。
- PAW3222：右FPC回路と候補フットプリントは [paw-right.md](paw-right.md) を参照。FPC向き、ラッチの空間、給電の電圧・電流は未確定。BMPのVCCをセンサーの3.3 V入力とみなさない。

正式な回路・部品の確定、実基板のERC/DRC・外形・配線は #53、筐体の物理評価は #52。
