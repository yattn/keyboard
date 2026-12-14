# PCB参照フットプリント

`C4.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod` は [KiSwitch の固定リビジョン](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod) から無改変で取得。MITライセンスを選択し、LICENSE-KiSwitch-MITを同梱する。ソケットの実物・メーカー図面との照合は #53。

`mise run pcb:draft` はマトリクス回路図とMX配置を `generated/pcb-draft/` に生成する。未確定の接点・電源・センサー・基板外形・配線は含めない。製造に使用しない。
