# ツール選定メモ

Phase 0ではPython標準ライブラリとPyYAMLだけで配列を検証・描画する。CAD、PCB、ZMKの統合は後続フェーズで実際に検証する。

| 候補 | 用途 | ライセンス・確認状況 |
|---|---|---|
| [PyYAML](https://pypi.org/project/PyYAML/) | YAML読み込み | MIT |
| [uv](https://docs.astral.sh/uv/guides/integration/docker/) | Python依存管理 | MIT / Apache-2.0 |
| [Ergogen](https://github.com/ergogen/ergogen) | 配列・基板生成 | MIT、フットプリントは別途確認 |
| [build123d](https://github.com/gumyr/build123d) | CAD生成 | Apache-2.0、依存は別途確認 |
| KiCad | PCB設計・検証 | 採用時にバージョンとライブラリの条件を確認 |
| ZMK | ファームウェア | 採用時にドライバーと依存の条件を確認 |

[参考記事](https://sizu.me/imaimai17468/posts/cve6x01isdfs)から共通設計データによる生成方針を参考にした。参考リポジトリのライセンスは未確認のため、コード・データは取り込まない。今回の配列生成処理は独立実装。

Python、uv、PyYAMLはバージョンタグまたはバージョン番号で固定した。コンテナイメージのダイジェスト固定と配布物のハッシュ固定は未対応。CAD・PCB・ZMKの組み合わせの動作確認は未実施。
