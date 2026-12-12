# 筐体の設計と印刷

[標準JSON](../design/keyboard-shape.json) と [case.yaml](../design/case.yaml)、[electronics.yaml](../design/electronics.yaml) を寸法の正本とする。出力は無通電の機構試作用であり、製造リリースではない。

## 印刷と組立

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の `c4-integration-cad` を使用する。`-ref-` は印刷品でなく干渉照合用包絡。寸法は実寸と公差を確認するまで試作値として扱う。

| 印刷するSTL | 置き方・役割 |
|---|---|
| c4-latch-coupon-upper-roof-down / c4-latch-coupon-bottom | 出力姿勢のまま。先に2点だけ印刷する。 |
| c4-{right,left}-upper | 天面をベッドへ。上面と側壁は一体。 |
| c4-{right,left}-bottom | 外底面をベッドへ。外周の固定フック・解除ラッチと電池枠を一体造形。 |
| c4-{right,left}-lid | 外面をベッドへ。独立した電池蓋を内向きピン2本で固定。 |
| c4-{right,left}-fit-board | 平置き。樹脂の位置確認板。電気的なPCBではない。 |
| c4-right-cup | 底をベッドへ。球受け・支持柱・センサーガイド。センサーの低い側に小さな接地リブがある。初層が浮いていないことを確認する。 |

確認には同じA1 mini・ノズル・材料・設定を使う。組立STEPと `-ref-` は印刷しない。

1. **試験片**：固定フックを先に掛け、反対側を閉じる。底から自由端を内側へ押し、底板を少し開く。固定フックが抜ける向きにずらして外す。数回繰り返し、手で外せること、がたつき・白化・割れがないことを確認。無理に押し込まない。
2. **右側**：無通電で仮組みする。球受けにセンサーと支持球を配置。位置確認板と球受けを底から入れ、主球は上から置く。球が軽く回り外して清掃できること、電源スイッチ・USB開口の位置、単3ダミーの独立交換、上面のたわみ・合わせ目、底板の保持と再組立を確認する。
3. **右の分解**：主球、電池蓋、ダミー、ケーブルを外す。上面を柔らかい布で支えてから、試験片と同様に底板を外す。位置確認板と球受けを手で支えながら底面側へ抜いてから、センサーを傾斜ガイドの高い側へ抜く。
4. **左側**：右が合格した場合だけ印刷し、球受けを除く同じ項目を無通電で確認。過大な力、割れ・白化、落下や再組立不能があればそこで止め、写真とスライス・材料条件を [#52](https://github.com/yattn/keyboard/issues/52) に記録する。

端子・絶縁部材は未選定。CF入り樹脂自体を絶縁材と見なさず、端子と導体の隔離を確認するまで実電池・給電は使わない。

## 外形

左右のキーと球、電池蓋・BMPの個別包絡から内周を生成し、共通壁厚だけ外にオフセットする。標準の自動外形は外周R5 mm、上縁R1 mm。外周と内周の円弧は同じ芯材から作り、直線の向きと側壁の厚みを維持する。丸みに合わせて切り詰めるのは仮基板の不要な縁のみ。部品包絡や基板の組立余裕を維持できない編集案・手動外形では、側壁厚に相当する従来の外周Rを使う。2D・編集3Dの外周は同じ円弧の20角形近似、上縁の正確な形状は精密CADに表示する。手前の斜辺はキー・球・PALMに沿わせる。PCB包絡はキーとBMPを収容する領域から電池通過部・球・センサー保持部を除く。

上面視のYは手前、角度は時計回り。JSONの `electronics` は右側の電池中心とBMPのUSB端面中心を指定し、左は鏡映する。

## 高さの根拠

球露出25mmを維持した場合の現行包絡による高さ下限（mm）。

| 制約 | 下限 |
|---|---:|
| 組込前のセンサー保持部（上下0.5mm離隔） | 18.187 |
| 電池＋絶縁材用空間＋底板＋プレート | 17.7 |
| USB挿入包絡と底板の非接触 | 17.5超 |

高さ18.4mmではUSB下面余裕0.9mm。基板位置確認板は底板の3つの座で支え、上側に浮き止めを設ける。球受けは底板の当たりで位置決めし、上面シェルとの間に収める。上面シェル裏にレンズと光路を逃がし、電源スイッチ開口だけを底面境界に通す。球開口の外には最小1mmの天井を残す。球・センサーの支持寸法は [球支持部](orbit40-support.md) を参照。

## 部品包絡の根拠

- [AA/LR6寸法図](https://www.microbattery.com/pub/media/tech-specs/energizer/energizer-alkaline-battery-003-2014.pdf): 最大長50.5mm、直径14.5mm。底面に絶縁材用0.5mm、下方へ53×15.5mmの通過空間を確保。長手方向の1/4・3/4位置の側方リブ、端止め、蓋座はすべて底板の一部とし、上方は上面一体シェルで閉じる。
- [BMP Boost](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/tree/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost): 下面実装、2.5mmコンスルー。PCB上面はプレート上面から5mm、基板厚1.6mmを試作値とする。USB挿入包絡13×35×8mm。参考寸法: [Kailhソケット](https://mkbd.ru/datasheets/Kailh/Kailh_hotswap-socket_MX-CPG151101S11.pdf)、[KiSwitchフットプリント](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod)。
- 電池蓋は両斜面付き二股ピンで軸方向に着脱する。筐体と底板の解除機構からは独立している。嵌合・弾性・疲労と工具なし交換は現物を評価する。
- [K3-1280S-F1](https://img.iceasy.com/product/product/files/202108/123CC646CF72A23B462032535BCF4159.pdf): 本体9.1×3.5×3.5mm（±0.2）、突出・移動量各2±0.2mm。仮包絡9.5×3.9×3.7mm、操作開口幅7mm、底面境界まで開放。
- [GT-F0501SR10-06S1101](https://www.dg-switch.com/uploads/soft/231226/GT-F0501SR10-XXXXX01.pdf): 6P・0.5mmピッチ、幅4.77mm、高さ1mm。開閉包絡5.2×3.8×3mmと直線入口4.1×4mmを確保する。ケーブル全経路ではない。

CAD寸法は試作値。物理的な評価項目と結果は [Issue #52](https://github.com/yattn/keyboard/issues/52) に記録する。

CADとPagesは空の出力先へ生成する。失敗した回は公開せず、Pages生成時に設計JSON・STL・組立STEPを同じ回の検証レポートのSHA-256と照合する。
