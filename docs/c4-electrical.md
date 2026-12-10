# C4 電気設計の候補

2026-12-05。公開されている参考機の設定に基づく配線候補。実機への配線指示・回路確定ではない。

## マトリクス

片側4行×6列。左22、右21スイッチを収容できる。通常キーの既存行1〜3は電気行0〜2、列0〜5をそのまま使用する。第4行は以下の候補とする。

| 電気行3 | C0 | C1 | C2 | C3 | C4 | C5 |
|---|---|---|---|---|---|---|
| 左 | L_PALM | 空 | 空 | L_T0 | L_T1 | L_T2 |
| 右 | R_PALM | 空 | 空 | 空 | R_T1 | R_T0 |

キーIDはC4 JSONに従う。左右各半分で共通GPIOを使用し、ZMKの右側列オフセットは6を候補とする。物理的な配線経路に合わせて第4行の割り当てを最終調整する。

## BMP Boost GPIO割り当て候補

参考機の行・列定義の先頭4行、6列を採用した場合。BMP Boost v0.2のボード定義でコネクタ番号を照合済み。右PAW3222とGPIOが重複しない。

| 信号 | nRF GPIO | Pro Micro表記 | BMP端子番号 |
|---|---|---|---:|
| R0 | P0.05 | D21 | 20 |
| R1 | P0.00 | D20 | 19 |
| R2 | P0.30 | D19 | 18 |
| R3 | P0.03 | D18 | 17 |
| C0 | P0.22 | D6 | 9 |
| C1 | P1.15 | D14 | 15 |
| C2 | P0.23 | D7 | 10 |
| C3 | P0.10 | D16 | 14 |
| C4 | P1.00 | D8 | 11 |
| C5 | P0.09 | D10 | 13 |

参考機は行を駆動し列をプルダウン付き入力とする。ダイオード方向とZMKのスキャン設定は実回路と照合して確定する。

## PAW3222（右側）

公開モジュールのFPC信号順と参考機のZMK設定を対応付けた候補。

| FPCピン | 信号 | nRF GPIO | BMP端子番号 |
|---:|---|---|---:|
| 1 | 3.3V（参考機のGPIO電源制御候補） | P0.08 | 1 |
| 2 | CS | P0.20 | 8 |
| 3 | MOTION | P0.19 | 7 |
| 4 | SDIO | P0.16 | 6 |
| 5 | SCLK | P0.18 | 5 |
| 6 | GND | — | — |

参考設定は3線SPI、最大設定値2MHz、CS/MOTION active-low、電源GPIO high-drive。SDIOはMOSI/MISO同一線。現物FPCの電極面・反転、供給電圧、起動電流、GPIO駆動能力、電源OFF時の逆給電を確認するまで接続・通電しない。右側の未割り当てコネクタGPIOはP0.11、P1.03、P1.14。電池測定・無線・USB等の内部用途は別途確認する。

## 電子部品の配置条件

BMP Boostと単3電池は完全内蔵する。アンテナ自体の配置条件・絶縁を確認する。フィラメントの種類は現段階の制約外。実部品の寸法、開口・固定・配線は未確定。トラックボール直下にはPCBを配置せず、必要ならPCBを切り欠く。PALMは通常MXの固定・ホットスワップと共通化する。

## 根拠

- [参考ZMK設定](https://github.com/sekigon-gonnoc/zmk-keyboard-torabo-tsuki-lp/tree/c3dfa3c963456b550845b29cf01f549531a0c05e)：torabo_tsuki_lp.dtsi、input-trackball.overlay、config/west.yml。
- [BMP Boost v0.2](https://github.com/sekigon-gonnoc/zmk-component-bmp-boost/tree/v0.2/boards/arm/bmp_boost)：bmp_boost.dts、arduino_pro_micro_pins.dtsi。
- [センサーモジュール公開仕様](https://github.com/sekigon-gonnoc/small-mouse-sensor-module/tree/7a3d1370efae4d07156033c25821c8bd5a35f769)：READMEのFPC信号表。

参考機のZMK v0.3・BMP Boost v0.2・PAW3222 torabo-tsuki ブランチは候補。依存の固定とビルド、回路図の完全照合、電気的成立性は未検証。現物の基板リビジョン、電池経路、アンテナ、技適確認も未完。実ピン割り当ては未確定であり、確定前のピン定義は生成入力に置かない。


## 実装寸法の参考資料

BMP Boostは17.78×33mm、13接点×2列、ピッチ2.54mm、列間隔15.24mm。PCB下面実装と2.5mmコンスルーを仮候補とする。現物の端子・基板方向・実装面高さを照合する。

- [BMP Boost公式資料・フットプリント](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/tree/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost)
- [KiSwitch MXホットスワップフットプリント](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod)（公開寸法を参照）
- [Kailh CPG151101S11 Rev.Bの寸法図](https://mkbd.ru/datasheets/Kailh/Kailh_hotswap-socket_MX-CPG151101S11.pdf)

## 単3対応 A案（2026-12-09、設計候補）

手持ちのtorabo-tsuki LP M付属単3ホルダーを流用する。参考機の電池・電源・マイコン周辺の設計を優先し、C4のMX、4×6マトリクス、40mm球、PALM、20mmケースに適応させる。

参照リビジョン：`af81e5480c8ae3580323c040b7426ec08cee6fb5` の [MサイズPCB](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/M-size/torabo-tsuki-lp-M.kicad_pcb)、[電池フットプリント](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/M-size/Library.pretty/battery_holder.kicad_mod)、[ビルドガイド](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/build-guide.md)。

- BT101/BT201のシルク外形57×17mm、端子間隔61mm、ランド3×2.2mm、長穴2×1.2mm。元のPCBには長さ57.3mm・深さ11mmの外周切り欠きがあり、同一PCBで両端を支持する。シルク寸法は実装包絡の保証ではない。V1ははんだ付け、V2は板ばねソケット。現物の版、端子形状・加工済み長さ・突出量を確認する。
- 電池+は+BATTからBMP Boost BAT（参照PCBのpad26）へ接続。電池−とBOOTはSPDT K3-1280S-F1の両端、共通はGND。左右でA/C割り当てが逆なので、BOOT操作を含め実物と照合する。
- 参考PCBのJ101/J201は1:GND, 2:SCLK, 3:SDIO, 4:MOTION, 5:CS, 6:VCC。センサーモジュール側の番号・FPC電極面との対応は要確認。フットプリントのパッド番号はZMKの端子番号と同一とは限らない。
- 参考機はBMP BoostをF.Cu側に実装する。C4では既存の下面実装・2.5mmコンスルーを候補とし、実際の向き、端子対応、アンテナ、電源スイッチの配置を再確認する。元の基板レイアウトを無条件でコピーしない。

### 現在の収容候補

配置の正本は `design/keyboard-shape.json`、仮寸法の正本は `design/electronics.yaml`。電池中心から61mm間隔の両端子を同一PCBで支持する。仮包絡は57×17×16.5mm（装着高さ未測定）、セル交換口は53×15.5mm。左右統合CADで仮包絡の干渉を検査する。参考機は上側から電池にアクセスするため、C4も上面交換を候補とする。底板支持を維持し、プレートに57×17mmの仮交換口を設ける。53×15.5mmはセルの直線通過確認用であり、実際の指掛かり・挿抜経路と端子は現物で確認する。端子周辺の銅箔、固定、配線、操作性は未検証。詳細は [C4統合設計](c4-integration.md)。

元の設計データはMIT、KiCadライブラリはCC BY-SA 4.0と例外規定。実データのコピー・改変時は[ライセンス](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/LICENSE)に従い、出典と必要な著作権表示を維持する。
