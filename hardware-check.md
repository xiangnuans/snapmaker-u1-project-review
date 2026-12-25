# Optional U1 validation

No hardware evidence is included. The sample files are software fixtures. Do not print them.

1. In Snapmaker Orca, make your own small test part using the verified U1 machine, material and nozzle profiles. Save project A.
2. Copy A and change only layer height within the supported range of the actual configuration. Save B. Record both heights and take screenshots. Keep any extra metadata changes in the report.
3. Run the comparison from README.md with those exact heights. Review the two files independently in Orca, including the active machine, toolheads, slice preview and material. Resolve any unexpected differences before proceeding.
4. Have the owner independently approve and run both jobs using their normal procedure. Record firmware and slicer versions, both project hashes, actual job status, photos of the two parts and anonymized job history. Keep machine, nozzle and material fixed.
5. Return anonymized print evidence with both reports. A stored setting alone cannot establish actual part dimensions, quality or print time.

---

# U1 实机验证

本轮未使用实体 U1。以下流程用于取得可交给评委复核的设备证据。

1. 在 Snapmaker Orca 选择实际的 U1 机型、喷嘴和耗材配置，用软件自带的简单几何体做一个约 12 × 12 × 4 mm 的小样件。保存基准项目 A。
2. 复制为项目 B，只改层高。例如在实际配置允许的范围内，把 0.20 mm 改为 0.24 mm。工具应报告该参数改变，无其他已存打印参数或模型条目改变。如果 Orca 保存时重写了附加数据，保留和说明实际报告。
3. 运行 `python3 u1_review.py A.3mf B.3mf --html u1-review.html > u1-review.json`。在 Orca 打开两个文件，逐一确认项目中显示的层高和喷嘴，截图保存。
4. 由设备操作人用其正常工作流程，只在确认配置安全匹配后切片并打印两份。保持机型、喷嘴和耗材一致，记录机器固件、Orca 版本、两个文件的 SHA-256、打印是否完成，以及两次任务记录。
5. 保留原始报告、两份项目与匿名化的完成记录或照片。使用实机结果说明从文件改动、软件复核到 U1 打印的完整过程。文件内数值只能用于核对预设参数，实体尺寸和表面质量需要另外测量。
