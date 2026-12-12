# 筐体の設計と印刷

[標準JSON](../design/keyboard-shape.json) と [case.yaml](../design/case.yaml)、[electronics.yaml](../design/electronics.yaml) を寸法の正本とする。出力は無通電の機構試作用であり、製造リリースではない。

## 印刷と組立

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の `c4-integration-cad` を使用する。`-ref-` は印刷品でなく干渉照合用包絡。寸法は実寸と公差を確認するまで試作値として扱う。

| STL（左右共通） | 印刷と役割 |
|---|---|
| c4-right-bottom | 外底面を下に。側壁、底蓋座、電池ガイド・端止め、クリップソケット、右の球受け・センサー台を一体造形。 |
| c4-right-plate | 平らな**上面を下に**して造形。下面の二股ピンを底ケースに垂直に差し込み、4か所の柱で打鍵荷重を受ける。 |
| c4-right-lid | 外面を下に造形。内向きの二股ピン2本で座に留める。外底面の指掛かりから外し、単3ダミーを底面方向へ取り出す。 |
| c4-right-fit-board | 平置き。別体基板の外形・位置確認用であり、電気的なPCBではない。 |

先に右側を**無通電・不活性ダミーのみ**で評価する。センサーはプレートと位置確認板を外し、傾斜ガイドの高い側から差し込む。球支持部にセラミック球を3個、主球を上から置く。筐体・蓋は印刷部品だけで組み立てる。閉じた底蓋、ケース、プレートの間に公称体積干渉がないこと、二股ピンを縮めた場合にガイドを通ることをCADで検査する。プレートを開くときは主球・底蓋・ダミーを先に取り外し、電池口中央からプレート裏を押す。両側のケースについて開口からプレート下面までの経路も照合する。保持力や工具なしで外せる力は計算だけで保証できない。過大な力・白化・割れがあれば押し込まない。

端子・絶縁部材は未選定。CF入り樹脂自体を絶縁材と見なさず、端子と導体の隔離を確認するまで実電池・給電は使わない。

## 外形

左右のキーと球、電池蓋・BMPの個別包絡から内周を生成し、共通壁厚だけ外にオフセットする。CAD外周は角に接する真円弧、上縁だけは上面から丸める。プレビューの20角形近似による外周との差は壁厚×(1−cos 9°) 以下。手前の斜辺はキー・球・PALMに沿わせる。PCB包絡はキーとBMPを収容する領域から電池通過部・球・センサー保持部・締結柱を除く。

上面視のYは手前、角度は時計回り。JSONの `electronics` は右側の電池中心とBMPのUSB端面中心を指定し、左は鏡映する。

## 高さの根拠

球露出25mmを維持した場合の現行包絡による高さ下限（mm）。

| 制約 | 下限 |
|---|---:|
| 組込前のセンサー保持部（上下0.5mm離隔） | 18.187 |
| 電池＋絶縁材用空間＋底板＋プレート | 17.7 |
| USB挿入包絡と底板の非接触 | 17.5超 |

高さ18.4mmではUSB下面余裕0.9mm。センサー固定台はプレート下面で分割し、レンズ・光路の形状だけをプレートの裏から逃がす。球開口の外には最小1mmの天井を残す。球・センサーの支持寸法は [球支持部](orbit40-support.md) を参照。

## 部品包絡の根拠

- [AA/LR6寸法図](https://www.microbattery.com/pub/media/tech-specs/energizer/energizer-alkaline-battery-003-2014.pdf): 最大長50.5mm、直径14.5mm。底面に絶縁材用0.5mm、下方へ53×15.5mmの通過空間を確保。長手方向の1/4・3/4位置の側方リブ、端止め、蓋座はすべて底ケースの一部とし、電池上方はプレートで閉じる。
- [BMP Boost](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/tree/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost): 下面実装、2.5mmコンスルー。PCB上面はプレート上面から5mm、基板厚1.6mmを試作値とする。USB挿入包絡13×35×8mm。参考寸法: [Kailhソケット](https://mkbd.ru/datasheets/Kailh/Kailh_hotswap-socket_MX-CPG151101S11.pdf)、[KiSwitchフットプリント](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod)。
- ケースと底蓋には同一の両斜面付き二股ピンを使い、軸方向に着脱する。ピン周囲の筒と段で圧縮荷重を支える。造形時の嵌合・弾性・疲労、蓋の指掛かり、工具なし交換は現物を評価する。
- [K3-1280S-F1](https://img.iceasy.com/product/product/files/202108/123CC646CF72A23B462032535BCF4159.pdf): 本体9.1×3.5×3.5mm（±0.2）、突出・移動量各2±0.2mm。仮包絡9.5×3.9×3.7mm、操作開口7×4.5mm。
- [GT-F0501SR10-06S1101](https://www.dg-switch.com/uploads/soft/231226/GT-F0501SR10-XXXXX01.pdf): 6P・0.5mmピッチ、幅4.77mm、高さ1mm。開閉包絡5.2×3.8×3mmと直線入口4.1×4mmを確保する。ケーブル全経路ではない。

CAD寸法は試作値。物理的な評価項目と結果は [Issue #52](https://github.com/yattn/keyboard/issues/52) に記録する。

CADとPagesは空の出力先へ生成する。失敗した回は公開せず、Pages生成時に設計JSON・STL・組立STEPを同じ回の検証レポートのSHA-256と照合する。
