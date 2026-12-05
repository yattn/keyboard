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

BMP Boostは左右背面にUSBを向け、アンテナ周辺に金属・銅箔・CF入り樹脂を近接させないようメーカー条件を確認する。電池サイズ・ホルダー寸法とPCB、ソケットの高さが未確定なので筐体の位置・開口・固定穴は確定しない。トラックボール直下にはPCBを配置せず、必要ならPCBを切り欠く。PALMは通常MXの固定・ホットスワップと共通化する。

## 根拠

- [参考ZMK設定](https://github.com/sekigon-gonnoc/zmk-keyboard-torabo-tsuki-lp/tree/c3dfa3c963456b550845b29cf01f549531a0c05e)：torabo_tsuki_lp.dtsi、input-trackball.overlay、config/west.yml。
- [BMP Boost v0.2](https://github.com/sekigon-gonnoc/zmk-component-bmp-boost/tree/v0.2/boards/arm/bmp_boost)：bmp_boost.dts、arduino_pro_micro_pins.dtsi。
- [センサーモジュール公開仕様](https://github.com/sekigon-gonnoc/small-mouse-sensor-module/tree/7a3d1370efae4d07156033c25821c8bd5a35f769)：READMEのFPC信号表。

参考機のZMK v0.3・BMP Boost v0.2・PAW3222 torabo-tsuki ブランチは候補。依存の固定とビルド、回路図の完全照合、電気的成立性は未検証。現物の基板リビジョン、電池経路、アンテナ、技適確認も未完。design/electronics.yamlのpin_assignmentは確定するまでnullを維持する。
