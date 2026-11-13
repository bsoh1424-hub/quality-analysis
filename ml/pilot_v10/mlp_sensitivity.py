# Sensitivity check: is the MLP gap a training artifact?
# Re-run MLP (model d) on grain + pre-mill D50 with 400 epochs instead of
# 150 and a slightly larger hidden layer (128/64), same 5-fold OOF.
# If R^2 barely moves, the RF advantage is not an undertraining artifact.
import numpy as np
import pandas as pd
from sklearn.metrics import r2_score
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler
import torch
import torch.nn as nn

torch.set_num_threads(4)

F21 = ["doe_li", "li_mean", "hum_mean", "hum_max", "jm_pressure", "jm_feed",
       "jm_bed", "jm_rpm", "jm_airflow", "jm_time", "hold_t", "na_mean",
       "na_max", "o2_mean", "hold_max", "hold_speed", "feed_std", "fe_mean",
       "fe_max", "cu_mean", "cu_max"]
NEW5 = ["ramp_slope", "theta", "log_theta", "trip_flag", "residence_time"]
df = pd.read_csv("pilot_dataset.csv")
X = df[F21 + NEW5].to_numpy(dtype=np.float64)
kf = KFold(n_splits=5, shuffle=True, random_state=42)


class MLPBig(nn.Module):
    def __init__(self, d_in):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(d_in, 128), nn.ReLU(),
                                 nn.Linear(128, 64), nn.ReLU(),
                                 nn.Linear(64, 1))
    def forward(self, x):
        return self.net(x).squeeze(-1)


for target in ["grain_size_nm", "pre_mill_d50_um"]:
    y = df[target].to_numpy(dtype=np.float64)
    oof = np.zeros(len(y))
    for fold, (tr, te) in enumerate(kf.split(X)):
        sc_x = StandardScaler().fit(X[tr])
        sc_y = StandardScaler().fit(y[tr].reshape(-1, 1))
        Xtr = sc_x.transform(X[tr]).astype(np.float32)
        Xte = sc_x.transform(X[te]).astype(np.float32)
        ytr = sc_y.transform(y[tr].reshape(-1, 1)).ravel().astype(np.float32)
        torch.manual_seed(1000 + fold)
        model = MLPBig(X.shape[1])
        opt = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
        loss_fn = nn.MSELoss()
        xt = torch.tensor(Xtr)
        yt = torch.tensor(ytr)
        for _ in range(400):
            perm = torch.randperm(len(xt))
            for i in range(0, len(xt), 32):
                idx = perm[i:i + 32]
                opt.zero_grad()
                loss = loss_fn(model(xt[idx]), yt[idx])
                loss.backward()
                opt.step()
        model.eval()
        with torch.no_grad():
            pred = model(torch.tensor(Xte)).numpy()
        oof[te] = sc_y.inverse_transform(pred.reshape(-1, 1)).ravel()
    print(f"MLP-big 400ep {target}: OOF R2 = {r2_score(y, oof):.3f} "
          f"(main run, 150ep 64/32: "
          f"{'0.462' if 'grain' in target else '0.623'})", flush=True)
