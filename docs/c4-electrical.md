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

BMP Boostと単3電池は完全内蔵する。旧単四収容確認CADは更新前の試作。アンテナ自体の配置条件・絶縁を確認する。フィラメントの種類は現段階の制約外。実部品の寸法、開口・固定・配線は未確定。トラックボール直下にはPCBを配置せず、必要ならPCBを切り欠く。PALMは通常MXの固定・ホットスワップと共通化する。

## 根拠

- [参考ZMK設定](https://github.com/sekigon-gonnoc/zmk-keyboard-torabo-tsuki-lp/tree/c3dfa3c963456b550845b29cf01f549531a0c05e)：torabo_tsuki_lp.dtsi、input-trackball.overlay、config/west.yml。
- [BMP Boost v0.2](https://github.com/sekigon-gonnoc/zmk-component-bmp-boost/tree/v0.2/boards/arm/bmp_boost)：bmp_boost.dts、arduino_pro_micro_pins.dtsi。
- [センサーモジュール公開仕様](https://github.com/sekigon-gonnoc/small-mouse-sensor-module/tree/7a3d1370efae4d07156033c25821c8bd5a35f769)：READMEのFPC信号表。

参考機のZMK v0.3・BMP Boost v0.2・PAW3222 torabo-tsuki ブランチは候補。依存の固定とビルド、回路図の完全照合、電気的成立性は未検証。現物の基板リビジョン、電池経路、アンテナ、技適確認も未完。design/electronics.yamlのpin_assignmentは確定するまでnullを維持する。


## C4収容候補（2026-12-06、旧単四試作案）

横置きの側面USB案では上面の端子突出が左右各5本でMX本体包絡と重なった。ユーザー合意により手前輪郭を固定し、内側の収容スペースを増やす縦置き案に変更した。比較の経緯はPR #34のコメントに残す。現行の寸法包絡は design/electronics.yaml の c4_placement、配置は trials/fan-C4.json の electronics、検証条件は [C4統合設計](c4-integration.md) を参照。

単四ホルダーSN4-1候補、50.5×13.2×11mm、底面取り出し口52.5×15.2mm。PCB下面Z13.4、床上面Z1.2。公称高さ余裕1.2mm。装着した電池・電線・固定・指の操作・蓋は未検証。

BMP Boostの外形17.78×33mm、13接点×2列、ピッチ2.54mm、列間隔15.24mm。PCB下面への縦置き、コンスルー高さ2.5mm候補。端子突出・ソケット・ボスの仮包絡を検査する。実基板の実装面高さ、端子方向と電気的互換性、アンテナ・電源・信号の条件は実物で照合する。USBは内側に追加した収容スペースの奥側段差から直接接続する候補。延長基板は追加しない。

参照：
- [BMP Boost公式資料・フットプリント](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/tree/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost)
- [KiSwitch MXホットスワップフットプリント](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod)（公開寸法を参照、CADコードやデータのコピーはしない）
- [Kailh CPG151101S11 Rev.Bの寸法図](https://mkbd.ru/datasheets/Kailh/Kailh_hotswap-socket_MX-CPG151101S11.pdf)
- [SN4-1の製品寸法](https://www.orange-book.com/ja/c/products/index.html?itemCd=SN41++++++++++++++++++++++++++4318)

## 単3対応 A案（2026-12-09、設計候補）

手持ちのtorabo-tsuki LP M付属単3ホルダーを流用する。SN3-1の新規選定は中止。参考機の電池・電源・マイコン周辺の設計を優先し、C4のMX、4×6マトリクス、40mm球、PALM、20mmケースに適応させる。

参照リビジョン：`af81e5480c8ae3580323c040b7426ec08cee6fb5` の [MサイズPCB](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/M-size/torabo-tsuki-lp-M.kicad_pcb)、[電池フットプリント](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/M-size/Library.pretty/battery_holder.kicad_mod)、[ビルドガイド](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/build-guide.md)。

- BT101/BT201のシルク外形57×17mm、端子間隔61mm、ランド3×2.2mm、長穴2×1.2mm。元のPCBには長さ57.3mm・深さ11mmの外周切り欠きがあり、同一PCBで両端を支持する。シルク寸法は実装包絡の保証ではない。V1ははんだ付け、V2は板ばねソケット。現物の版、端子形状・加工済み長さ・突出量を確認する。
- 電池+は+BATTからBMP Boost BAT（参照PCBのpad26）へ接続。電池−とBOOTはSPDT K3-1280S-F1の両端、共通はGND。左右でA/C割り当てが逆なので、BOOT操作を含め実物と照合する。
- 参考PCBのJ101/J201は1:GND, 2:SCLK, 3:SDIO, 4:MOTION, 5:CS, 6:VCC。センサーモジュール側の番号・FPC電極面との対応は要確認。フットプリントのパッド番号はZMKの端子番号と同一とは限らない。
- 参考機はBMP BoostをF.Cu側に実装する。C4では既存の下面実装・2.5mmコンスルーを候補とし、実際の向き、端子対応、アンテナ、電源スイッチの配置を再確認する。元の基板レイアウトを無条件でコピーしない。

### 独立CADの収容候補

右側C4上面視座標（mm）。左は従来どおり鏡映するが、電気的な端子対応は個別に検証する。

| 項目 | 候補 |
|---|---|
| 電池中心・角度 | (-47.5, 40)、90° |
| 端子中心 | (-47.5, 9.5)、(-47.5, 70.5) |
| BMP USB側端面・角度 | (-28, 32.5)、0° |
| 収納領域内周 | X -57.2〜-18.61、Y 6.5〜73.5 |
| PCB側部支持 | X -38.5〜-18.61、Y 7〜73 |
| PCB端部支持 | X -50〜-36、Y 7〜11.35 / 68.65〜73 |
| ホルダーの仮包絡 | 57×17×16.5（高さ未測定） |
| 電池のみの底面交換口 | 53×15.5（仮開口、ホルダーの開口方向・操作性未確認） |
| 外寸 | 166.286×116.743×20 |

前回の単3収容候補に端子支持と長穴を追加した右側独立CadQueryモデルでは、ホルダー対PCB・筐体・BMP・球、PCB対筐体、USB包絡対筐体・電池・PCB、セルの直方体取り出し包絡対筐体・PCB・BMPの交差体積はいずれも0。PCB・底・プレートは各有効な単一立体。Y≥80の底・プレートの立体差分0、Z12.5の断面最小壁厚約1.975mm、ホルダー上の暫定隙間0.8mm。端子周辺の銅箔・基板端クリアランス、V2ソケット包絡、実際の保持力・固定・配線・指の操作は未検証。この独立試作には56°実センサー保持部と左側の完全な干渉検査は含まれない。後続の統合CADでは別途検証する。

既存の `case_outline.py`、`c4_integration.py`、`shape-model.js` と既存回帰テストへ反映した。参考機のホルダーはボトムプレートに接地し上側カバーからアクセスするため、底面開口と仮包絡の無干渉だけでは実際の電池交換を保証できない。実物の開口方向と端子を照合し、必要に応じて開口側を変更する。上記は設計初期値であり、別の恒久的なCAD生成系を導入しない。外周・PCB連結、壁厚、保護輪郭、180mm造形範囲、電池端子支持、USB挿入、セル交換経路を検証する。手持ち現物の寸法が判明したら仮包絡を置換する。旧SN3-1相当の試作結果は実物適合の根拠に使わない。

元の設計データはMIT、KiCadライブラリはCC BY-SA 4.0と例外規定。実データのコピー・改変時は[ライセンス](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/LICENSE)に従い、出典と必要な著作権表示を維持する。
