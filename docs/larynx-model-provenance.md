# Laryngeal mechanism lab — asset provenance

## Optional 3D reference

- **Asset:** Larynx with Muscles and Ligaments
- **Creator / publisher:** University of Dundee School of Medicine, TILT / Centre for Anatomy and Human Identification (CAHID)
- **Medical artist:** Eve Laws
- **Original model:** https://sketchfab.com/3d-models/larynx-with-muscles-and-ligaments-3b247ff11b104e24acbb1c453f5bad46
- **Institutional project context:** https://www.dundee.ac.uk/tilt/medical-illustration/parapharyngeal-space
- **Model purpose:** ENT teaching; model covers laryngeal muscles, cartilages and ligaments.
- **Provenance note:** University of Dundee identifies this as one of its TILT/CAHID teaching models. The model is embedded from Sketchfab; OperaLab. does not download, modify, or redistribute the mesh.
- **Licence note:** A public legal-credit page identifies this Dundee model as CC BY-NC-SA 4.0: https://masterclass.morgavi.fr/mentions-legales. The original Sketchfab model page remains the primary place to verify current model attribution and licence before any reuse beyond the embedded viewer. Non-commercial and ShareAlike conditions must be respected; re-check before any commercial use or asset extraction.
- **Presentation:** Third-party Sketchfab viewer embed; no local copy of the model.
- **Known limitation:** The model is a static anatomical reference. The mechanism controls on the page change the selected Gray plate, landmarks and explanatory text only; they do not animate the model or simulate validated cartilage motion, tissue deformation, vocal-fold vibration, or muscle force.

## Scientific references

- NCBI Bookshelf, Anatomy of the Larynx: https://www.ncbi.nlm.nih.gov/books/NBK538202/
- NCBI Bookshelf, Laryngeal Muscles: https://www.ncbi.nlm.nih.gov/books/NBK545265/
- University of Dundee TILT project description: https://www.dundee.ac.uk/tilt/medical-illustration/parapharyngeal-space

## Editorial rule

Do not describe this asset as a calibrated life-size specimen or a patient-specific reconstruction. Do not infer exact dimensions from the viewer. If future interactive movement is added, use independently validated joint axes, attachment data, motion ranges, and a review by a qualified anatomist or laryngologist. Keep static anatomical truth visually distinct from explanatory motion graphics.

## 当前图版与资料核对

图谱与喉部机制使用 Henry Gray《Anatomy of the Human Body》1918 年版的公版图。Wikimedia Commons 原图页可按图号查找，例如 [Fig. 958](https://commons.wikimedia.org/wiki/File:Gray958.png)。页面的图号直接链接对应文件页，保留原图和原文标记。三维参考模型仅在读者主动载入时连接 Sketchfab。

| 图号 | 读图要点 |
| --- | --- |
| 994 | 头颈正中矢状面，面向图右。喉部的标记用于定位区域。 |
| 970、391、965、392 | 心肺、膈肌、胸廓投影、腹外斜肌。965 显示体表投影，不能用来辨认肋间肌的分层。 |
| 958、959、957 | 从后方辨认环杓后肌和杓间肌，从侧方辨认环杓侧肌、甲杓肌及环甲肌。 |
| 956、960 | 两张上面观的方向相反。956 的会厌在图上方，960 的甲状软骨前角在图下方。 |

- 发布清单与文件校验值见 [research/anatomy-plates.json](../research/anatomy-plates.json)。更换原图前应核对原书、图号、权利状态、朝向及标注坐标，不能只替换校验值。旧版五张声门图与三张重绘图不进发布包。
- 词条在 [data/voice-structures.json](../data/voice-structures.json)，出处按编号关联 [research/evidence.json](../research/evidence.json)。声门与声门裂采用 [NLM MeSH](https://www.ncbi.nlm.nih.gov/mesh/D005931) 的区分。另见 [Zhang 对发声力学的综述](https://pmc.ncbi.nlm.nih.gov/articles/PMC5412481/)。资料核对和程序检查不能代替专业人员审校。
- 运行 `python research/validate.py`、`node scripts/build-public.mjs --production`、`node scripts/check-public.mjs`。在现有响应式检查中验证十个部位、五组肌肉、两张上面观的图版与出处、检索与无结果状态。人工复查时应放大核对原图引线，并在手机上切换部位检查标记位置。
