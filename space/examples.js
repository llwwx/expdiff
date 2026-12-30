// Auto-generated from examples/ by scripts/build_space_examples.py — do not edit by hand.
window.EXPDIFF_EXAMPLES = [
  {
    "id": "01_scale_mismatch",
    "title": "01 Scale Mismatch",
    "tag": "0–1 vs 0–100%",
    "kind": "broken",
    "story": "v2 switched OA/AA to percent. Ours on Indian Pines looks like +88.2 but is a 0.32-point drop.",
    "fileA": "v1.csv",
    "fileB": "v2.csv",
    "a": "dataset,method,OA,AA,Kappa\nIndian Pines,SVM,0.8012,0.7655,0.7731\nIndian Pines,Ours,0.8942,0.8711,0.8790\nPavia U,SVM,0.8836,0.8571,0.8452\nPavia U,Ours,0.9455,0.9301,0.9276\n",
    "b": "dataset,method,OA,AA,Kappa\nIndian Pines,SVM,80.12,76.55,0.7731\nIndian Pines,Ours,89.10,87.11,0.8790\nPavia U,SVM,88.36,85.71,0.8452\nPavia U,Ours,94.55,93.01,0.9276\n"
  },
  {
    "id": "02_polarity_trap",
    "title": "02 Polarity Trap",
    "tag": "RMSE ↑ is bad",
    "kind": "broken",
    "story": "Errors went UP on Chikusei: a naive v2-v1 sign reads +0.287 RMSE as a gain.",
    "fileA": "v1.csv",
    "fileB": "v2.csv",
    "a": "scene,method,RMSE,MAE,SAM,PSNR\nChikusei,Bicubic,3.512,2.410,4.21,32.18\nChikusei,Ours,2.104,1.388,2.95,36.40\nHouston,Bicubic,4.120,2.905,5.02,30.77\nHouston,Ours,2.533,1.702,3.41,34.92\n",
    "b": "scene,method,RMSE,MAE,SAM,PSNR\nChikusei,Bicubic,3.512,2.410,4.21,32.18\nChikusei,Ours,2.391,1.554,3.18,35.71\nHouston,Bicubic,4.120,2.905,5.02,30.77\nHouston,Ours,2.410,1.650,3.30,35.20\n"
  },
  {
    "id": "03_reorder_pm",
    "title": "03 Reorder & ±",
    "tag": "Permuted CSV",
    "kind": "broken",
    "story": "Rows reversed, columns permuted, '±' rewritten as '+-': git diff marks every line; only Ours changed.",
    "fileA": "v1.csv",
    "fileB": "v2.csv",
    "a": "method,backbone,mIoU,mAcc,aAcc\nDeepLabV3+,R50,79.32 ± 0.41,86.10 ± 0.35,95.90 ± 0.08\nSegFormer,MiT-B2,81.05 ± 0.30,88.02 ± 0.27,96.31 ± 0.05\nMask2Former,R50,80.44 ± 0.52,87.40 ± 0.44,96.12 ± 0.07\nOurs,MiT-B2,82.10 ± 0.28,88.95 ± 0.22,96.48 ± 0.06\n",
    "b": "backbone,method,aAcc,mIoU,mAcc\nMiT-B2,Ours,96.50+-0.05,83.02+-0.25,89.61+-0.20\nR50,Mask2Former,96.12+-0.07,80.44+-0.52,87.40+-0.44\nMiT-B2,SegFormer,96.31+-0.05,81.05+-0.30,88.02+-0.27\nR50,DeepLabV3+,95.90+-0.08,79.32+-0.41,86.10+-0.35\nMiT-B2,Ours + CRF,96.60+-0.06,83.20+-0.31,89.70+-0.25\n"
  },
  {
    "id": "04_seed_noise",
    "title": "04 Seed Noise",
    "tag": "+0.04 inside ±0.65",
    "kind": "broken",
    "story": "+0.04 Acc and +0.06 F1 sit far inside a ±0.65 seed band: not a gain.",
    "fileA": "v1.md",
    "fileB": "v2.md",
    "a": "| Method | Acc ↑ | F1 ↑ |\n|---|---:|---:|\n| Baseline | 91.20 ± 0.58 | 88.71 ± 0.70 |\n| + Adapter | 94.12 ± 0.65 | 91.05 ± 0.61 |\n",
    "b": "| Method | Acc ↑ | F1 ↑ |\n|---|---:|---:|\n| Baseline | 91.20 ± 0.58 | 88.71 ± 0.70 |\n| + Adapter | **94.16 ± 0.65** | **91.11 ± 0.66** |\n"
  },
  {
    "id": "05_hidden_subgroup",
    "title": "05 Hidden Subgroup",
    "tag": "Hard −8.5 masked",
    "kind": "broken",
    "story": "Overall +0.8 hides an 8.5-point collapse on the Hard subset.",
    "fileA": "v1.csv",
    "fileB": "v2.csv",
    "a": "model,Overall ↑,Easy ↑,Medium ↑,Hard ↑\nBaseline,71.40,88.20,72.10,48.90\nOurs,75.30,91.80,76.40,52.60\n",
    "b": "model,Overall ↑,Easy ↑,Medium ↑,Hard ↑\nBaseline,71.40,88.20,72.10,48.90\nOurs,76.10,94.90,78.80,44.10\n"
  },
  {
    "id": "06_unfair_overhead",
    "title": "06 Unfair Overhead",
    "tag": "GPU & missing cost",
    "kind": "broken",
    "story": "Ours 'got faster' only because it moved to an A100; Mask2Former lost its latency entry.",
    "fileA": "v1.csv",
    "fileB": "v2.csv",
    "a": "method,mIoU,Params (M),Latency (ms),GPU\nSegFormer-B2,81.05,27.5,41.2,V100\nMask2Former,80.44,44.0,63.5,V100\nOurs,82.10,29.1,45.8,V100\n",
    "b": "method,mIoU,Params (M),Latency (ms),GPU\nSegFormer-B2,81.05,27.5,41.2,V100\nMask2Former,80.44,44.0,,V100\nOurs,82.30,29.1,28.9,A100\n"
  },
  {
    "id": "07_raw_seed_runs",
    "title": "07 Raw Seed JSONL",
    "tag": "5-seed aggregation",
    "kind": "broken",
    "story": "Raw per-seed runs (5 seeds) are aggregated to mean ± std before diffing; LoRA on MRPC lost ~2.5 points of acc/F1, while its loss shift stays inside the overlapping error bars.",
    "fileA": "v1.jsonl",
    "fileB": "v2.jsonl",
    "a": "{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 0, \"acc\": 92.01, \"f1\": 88.63, \"loss\": 0.2171}\n{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 1, \"acc\": 91.99, \"f1\": 87.98, \"loss\": 0.2172}\n{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 2, \"acc\": 92.49, \"f1\": 88.59, \"loss\": 0.2217}\n{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 3, \"acc\": 92.19, \"f1\": 88.58, \"loss\": 0.2186}\n{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 4, \"acc\": 91.52, \"f1\": 88.78, \"loss\": 0.2205}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 0, \"acc\": 91.97, \"f1\": 87.14, \"loss\": 0.211}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 1, \"acc\": 91.49, \"f1\": 87.69, \"loss\": 0.2197}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 2, \"acc\": 91.78, \"f1\": 88.13, \"loss\": 0.2156}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 3, \"acc\": 91.91, \"f1\": 88.08, \"loss\": 0.2154}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 4, \"acc\": 92.4, \"f1\": 88.15, \"loss\": 0.2224}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 0, \"acc\": 91.88, \"f1\": 88.07, \"loss\": 0.2167}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 1, \"acc\": 92.06, \"f1\": 88.68, \"loss\": 0.2189}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 2, \"acc\": 91.94, \"f1\": 87.97, \"loss\": 0.216}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 3, \"acc\": 92.53, \"f1\": 88.04, \"loss\": 0.2185}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 4, \"acc\": 92.25, \"f1\": 87.73, \"loss\": 0.2179}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 0, \"acc\": 92.26, \"f1\": 86.99, \"loss\": 0.2165}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 1, \"acc\": 91.76, \"f1\": 87.53, \"loss\": 0.2202}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 2, \"acc\": 91.78, \"f1\": 87.24, \"loss\": 0.2215}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 3, \"acc\": 92.03, \"f1\": 88.33, \"loss\": 0.2237}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 4, \"acc\": 91.93, \"f1\": 87.95, \"loss\": 0.2129}\n",
    "b": "{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 0, \"acc\": 92.01, \"f1\": 88.63, \"loss\": 0.2171}\n{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 1, \"acc\": 91.99, \"f1\": 87.98, \"loss\": 0.2172}\n{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 2, \"acc\": 92.49, \"f1\": 88.59, \"loss\": 0.2217}\n{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 3, \"acc\": 92.19, \"f1\": 88.58, \"loss\": 0.2186}\n{\"task\": \"SST-2\", \"method\": \"Full FT\", \"seed\": 4, \"acc\": 91.52, \"f1\": 88.78, \"loss\": 0.2205}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 0, \"acc\": 91.97, \"f1\": 87.14, \"loss\": 0.211}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 1, \"acc\": 91.49, \"f1\": 87.69, \"loss\": 0.2197}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 2, \"acc\": 91.78, \"f1\": 88.13, \"loss\": 0.2156}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 3, \"acc\": 91.91, \"f1\": 88.08, \"loss\": 0.2154}\n{\"task\": \"SST-2\", \"method\": \"LoRA\", \"seed\": 4, \"acc\": 92.4, \"f1\": 88.15, \"loss\": 0.2224}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 0, \"acc\": 91.88, \"f1\": 88.07, \"loss\": 0.2167}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 1, \"acc\": 92.06, \"f1\": 88.68, \"loss\": 0.2189}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 2, \"acc\": 91.94, \"f1\": 87.97, \"loss\": 0.216}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 3, \"acc\": 92.53, \"f1\": 88.04, \"loss\": 0.2185}\n{\"task\": \"MRPC\", \"method\": \"Full FT\", \"seed\": 4, \"acc\": 92.25, \"f1\": 87.73, \"loss\": 0.2179}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 0, \"acc\": 89.76, \"f1\": 84.49, \"loss\": 0.2227}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 1, \"acc\": 89.26, \"f1\": 85.03, \"loss\": 0.2265}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 2, \"acc\": 89.28, \"f1\": 84.74, \"loss\": 0.2278}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 3, \"acc\": 89.53, \"f1\": 85.83, \"loss\": 0.23}\n{\"task\": \"MRPC\", \"method\": \"LoRA\", \"seed\": 4, \"acc\": 89.43, \"f1\": 85.45, \"loss\": 0.2191}\n"
  },
  {
    "id": "healthy",
    "title": "08 Healthy LaTeX",
    "tag": "Clean booktabs diff",
    "kind": "healthy",
    "story": "Clean iteration: Ours gains on both datasets beyond the seed band and loses 0.04M parameters.",
    "fileA": "v1.tex",
    "fileB": "v2.tex",
    "a": "\\begin{tabular}{llccc}\n\\toprule\nDataset & Method & OA (\\%) $\\uparrow$ & Kappa $\\uparrow$ & Params (M) $\\downarrow$ \\\\\n\\midrule\n\\multirow{3}{*}{Indian Pines} & SpectralFormer & $81.76_{\\pm 0.42}$ & $0.792_{\\pm 0.005}$ & 0.35 \\\\\n & HybridSN & $85.13_{\\pm 0.51}$ & $0.830_{\\pm 0.006}$ & 5.12 \\\\\n & Ours & $\\mathbf{88.02_{\\pm 0.33}}$ & $\\mathbf{0.864_{\\pm 0.004}}$ & 0.92 \\\\\n\\midrule\n\\multirow{3}{*}{Pavia U} & SpectralFormer & $91.07_{\\pm 0.30}$ & $0.881_{\\pm 0.004}$ & 0.35 \\\\\n & HybridSN & $93.40_{\\pm 0.28}$ & $0.912_{\\pm 0.003}$ & 5.12 \\\\\n & Ours & $\\mathbf{95.21_{\\pm 0.25}}$ & $\\mathbf{0.936_{\\pm 0.003}}$ & 0.92 \\\\\n\\bottomrule\n\\end{tabular}\n",
    "b": "\\begin{tabular}{llccc}\n\\toprule\nDataset & Method & OA (\\%) $\\uparrow$ & Kappa $\\uparrow$ & Params (M) $\\downarrow$ \\\\\n\\midrule\n\\multirow{3}{*}{Indian Pines} & SpectralFormer & $81.76_{\\pm 0.42}$ & $0.792_{\\pm 0.005}$ & 0.35 \\\\\n & HybridSN & $85.13_{\\pm 0.51}$ & $0.830_{\\pm 0.006}$ & 5.12 \\\\\n & Ours & $\\mathbf{89.47_{\\pm 0.29}}$ & $\\mathbf{0.881_{\\pm 0.004}}$ & 0.88 \\\\\n\\midrule\n\\multirow{3}{*}{Pavia U} & SpectralFormer & $91.07_{\\pm 0.30}$ & $0.881_{\\pm 0.004}$ & 0.35 \\\\\n & HybridSN & $93.40_{\\pm 0.28}$ & $0.912_{\\pm 0.003}$ & 5.12 \\\\\n & Ours & $\\mathbf{95.98_{\\pm 0.21}}$ & $\\mathbf{0.945_{\\pm 0.003}}$ & 0.88 \\\\\n\\bottomrule\n\\end{tabular}\n"
  },
  {
    "id": "09_incomplete_run",
    "title": "09 Incomplete Run",
    "tag": "Test & RMSE omitted",
    "kind": "broken",
    "story": "Validation OA rises, but the Test row and RMSE column vanish. Enable Require baseline to catch both omissions.",
    "fileA": "v1.csv",
    "fileB": "v2.csv",
    "a": "dataset,OA,RMSE\nVal,0.80,4.1\nTest,0.76,4.5\n",
    "b": "dataset,OA\nVal,0.83\n"
  }
];
