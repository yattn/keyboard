# 右基板のPAW3222モジュール接続案（HW-006・REQ-019）

生成する `matrix-right.kicad_sch` のJ201は、Torabo Tsuki LP Mの14 mmセンサーモジュール用。センサーIC単体の端子図ではない。**製造・通電用ではない。**

- [LPの部品表](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/build-guide.md#L18)の6極・0.5 mmピッチ・両端の電極が同一面のケーブルを前提に、[モジュールの端子順](https://github.com/sekigon-gonnoc/small-mouse-sensor-module/blob/7a3d1370efae4d07156033c25821c8bd5a35f769/README.md#L13-L26)を反転した。[LP M](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/M-size/torabo-tsuki-lp-M.kicad_pcb)・[LP L](https://github.com/sekigon-gonnoc/torabo-tsuki-lp/blob/af81e5480c8ae3580323c040b7426ec08cee6fb5/pcb/L-size/torabo-tsuki-lp-L.kicad_pcb)のJ201と同じく1番と固定脚2個はGND、6番はモジュール1番。電極面の異なるケーブルでは電源とGNDが逆になるため、実物の電極面・全6線の導通・隣接短絡のないことを無通電で確認する。
- [G-Switchの下接点型](https://dg-switch.com/fpcljq/0_5mm_Pitch/3681.html)の[推奨ランド図 A0・6極](https://www.dg-switch.com/uploads/soft/231226/GT-F0501SR10-XXXXX01.pdf)を使う。LP M/Lと同じく基板裏面（B.Cu）に置き、挿入口をセンサー窓へ向ける（＋Y）。天板側から見てXの小さい順に6〜1番。原点は閉じた本体の中心で、座標は筐体CADと同じ `case.yaml`。電極は基板側。J201側の端末は幅3.50±0.10、厚さ0.30±0.03、導体露出長3.00 mm以上。
- モジュールの説明が参照する[ヒロセのシリーズカタログ（2・5頁）](https://www.hirose.com/ja/product/document?clcode=CL0580-0402-3-10&documentid=D31611_ja&documenttype=Catalog&lang=ja&productname=FH19C-20S-0.5SH%2810%29&series=FH19C__FH19SC)では、推奨端末厚はFH19Cが0.20±0.03、FH19SCが0.30±0.03 mm。導体露出長はどちらも2.5±0.3 mmで、J201側との共通範囲がない。搭載品番は未確認。両端が同一面でも同一寸法でよいとは限らないため、現物の型番とケーブル両端の仕様を照合する。
- [筐体CAD](../docs/c4-integration.md#部品包絡の根拠)の直線入口4 mmは基板窓まで。標準配置で幅3.40 mmの帯を水平のまま延ばすと、厚さを無視しても[保持溝](../scripts/orbit_sensor.py)の高さ方向の投影は3.40×sin(58.5°)≒2.90 mmで、溝の2.80 mmを超える。LPの100 mmは比較基準。補強部を曲げずに溝の傾きに合わせられるか、基板を下げてコネクタを開閉できる余長があり、組立時に挟まないかを無通電で確認する。
- [LPの3線SPI設定](https://github.com/sekigon-gonnoc/zmk-keyboard-torabo-tsuki-lp/blob/c3dfa3c963456b550845b29cf01f549531a0c05e/snippets/input-trackball/input-trackball.overlay)を基にP0.08を高駆動の `PAW_POWER` 候補とする。LP M/LのJ201.6は、ネット名がVCCでも実際にはLP U201.2（P0.08）であり、[BMP Boostの通常ヘッダ](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/README.md#L26-L63)21番のVCCにはつながらない。[公式拡張例](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/blob/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost/README.md#L102-L145)も同モジュールを別のGPIOで給電する。
- モジュールの「3.3V」表記と動作電流0.27 mAは許容電圧・突入電流の保証ではない。[nRF52840のGPIO仕様](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/gpio.html)ではVDDが仮に2.4 Vなら、高駆動・3 mAの試験点の出力Highは2.0～2.4 V。現物の版と単3の使用範囲・電池なしUSBで、起動時の電圧・電流、信号レベル、停止時の逆給電をLPの同版と比較するまで直結を確定しない。
- CS・MOTIONは負論理、SDIOは送受信共用、SCLKは設定上限2 MHz。[候補ドライバ](https://github.com/sekigon-gonnoc/zmk-driver-paw3222/blob/0e1835c57f88d215ce401b6d0901f361629621fc/src/paw3222.c#L699-L764)のデバイスサスペンドでは給電とMOTION割込みを止める。通常待機とは区別し、最初の球操作での復帰・入力の取りこぼしを現物で確認する（REQ-024）。

## 無通電での照合表（#137・#138）

番号は各コネクタの端子番号。基板を裏返しても読み替えない。生成時には保存後のJ201の基板面と端子順も検査するが、ケーブルの向きや実物の導通までは判定しない。

| J201 | モジュール | 信号 | C4のBMP U1 |
| --- | --- | --- | --- |
| 1 | 6 | GND | 3・4・23・26、J201固定脚2個と共通 |
| 2 | 5 | SCLK | 5 (P0.18) |
| 3 | 4 | SDIO | 6 (P0.16) |
| 4 | 3 | MOTION | 7 (P0.19) |
| 5 | 2 | CS | 8 (P0.20) |
| 6 | 1 | 給電候補 | 1 (P0.08) |

SCLKの基板配線長はBMPの位置で変わる。評価する版の `pcb/routes-right.json` の `PAW_SCLK` と再読込した基板で長さとビア数を照合し、FPC分は分けて #137 に記録する。SCLKとGNDはJ201手前まで表面を並走し、それぞれビア1個で裏面に移る。長さだけで再配線や動作保証はしない。実ケーブルを含めた波形・通信エラー、起動・休眠・復帰時の電圧降下と信号線（特にCS・SDIO）からの逆給電は別途通電承認後に確認する。ポインターのXY方向も実装姿勢で照合し、LPの反転設定をそのまま転用しない。
