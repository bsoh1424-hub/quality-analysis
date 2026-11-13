# Pilot v10 OOF comparison (new files only; v9 untouched).
#
# Models (5-fold OOF, KFold shuffle random_state=42 — same convention as
# ml/predict_oof.py):
#   (a) RF on hold_mean only            — the "v9 knowledge" baseline
#   (b) RF on the 21 cause.py features  — v9 predict-v2 input set
#   (c) RF on 21 + 5 new shape/heat features
#   (d) PyTorch MLP on 21 + 5 new features
#   (e1) PyTorch 1D-CNN on raw furnace_temp profile (32 zones)
#   (e2) PyTorch 1D-CNN on raw 3-channel profile (temp, o2, line_speed)
# Targets: grain_size_nm, pre_mill_d50_um, d50_um, ex_li_ppm.
# ex_li_ppm is a NEGATIVE CONTROL: its v9 formula does not use Theta, so
# the new features should not help it.
#
# Metric: out-of-fold R^2 per target, then the mean across the four targets.
# Torch models: inputs standardised on the train fold only; targets
# standardised on the train fold only; Adam lr=1e-3, wd=1e-4, batch 32,
# 150 epochs, fixed seeds. RF: n_estimators=300 (v9 OOF convention).
import time
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import r2_score
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler

import torch
import torch.nn as nn

torch.set_num_threads(4)

F21 = [
    "doe_li", "li_mean", "hum_mean", "hum_max",
    "jm_pressure", "jm_feed", "jm_bed", "jm_rpm", "jm_airflow", "jm_time",
    "hold_t", "na_mean", "na_max", "o2_mean", "hold_max", "hold_speed",
    "feed_std", "fe_mean", "fe_max", "cu_mean", "cu_max",
]
NEW5 = ["ramp_slope", "theta", "log_theta", "trip_flag", "residence_time"]
TARGETS = ["grain_size_nm", "pre_mill_d50_um", "d50_um", "ex_li_ppm"]

df = pd.read_csv("pilot_dataset.csv")
prof = np.load("pilot_profiles.npz", allow_pickle=True)
X_temp = prof["furnace_temp"].astype(np.float32)          # (500, 32)
X_o2 = prof["o2_conc"].astype(np.float32)
X_spd = prof["line_speed"].astype(np.float32)
assert (prof["lot_id"] == df["lot_id"].to_numpy()).all()

N_SPLITS = 5
kf = KFold(n_splits=N_SPLITS, shuffle=True, random_state=42)


def oof_rf(X, y, seed=42):
    oof = np.zeros(len(y))
    for tr, te in kf.split(X):
        m = RandomForestRegressor(n_estimators=300, random_state=seed, n_jobs=-1)
        m.fit(X[tr], y[tr])
        oof[te] = m.predict(X[te])
    return r2_score(y, oof), oof


class MLP(nn.Module):
    def __init__(self, d_in):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(d_in, 64), nn.ReLU(),
            nn.Linear(64, 32), nn.ReLU(),
            nn.Linear(32, 1))
    def forward(self, x):
        return self.net(x).squeeze(-1)


class CNN1d(nn.Module):
    def __init__(self, n_ch):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv1d(n_ch, 16, 3, padding=1), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(16, 32, 3, padding=1), nn.ReLU(),
            nn.AdaptiveAvgPool1d(1), nn.Flatten(),
            nn.Linear(32, 1))
    def forward(self, x):
        return self.net(x).squeeze(-1)


def train_torch(model, Xtr, ytr, seed, epochs=150, batch=32, lr=1e-3):
    torch.manual_seed(seed)
    np.random.seed(seed)
    model.train()
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = nn.MSELoss()
    xt = torch.tensor(Xtr, dtype=torch.float32)
    yt = torch.tensor(ytr, dtype=torch.float32)
    n = len(xt)
    for _ in range(epochs):
        perm = torch.randperm(n)
        for i in range(0, n, batch):
            idx = perm[i:i + batch]
            opt.zero_grad()
            loss = loss_fn(model(xt[idx]), yt[idx])
            loss.backward()
            opt.step()
    return model


def oof_torch(kind, X, y, seed_base=1000):
    """kind: 'mlp' (X: 2D tabular) or 'cnn1'/'cnn3' (X: 3D profiles)."""
    oof = np.zeros(len(y))
    for fold, (tr, te) in enumerate(kf.split(X)):
        if kind == "mlp":
            sc_x = StandardScaler().fit(X[tr])
            Xtr, Xte = sc_x.transform(X[tr]), sc_x.transform(X[te])
        else:
            # per-channel standardisation over train fold (all zones)
            mu = X[tr].mean(axis=(0, 2), keepdims=True)
            sd = X[tr].std(axis=(0, 2), keepdims=True) + 1e-8
            Xtr, Xte = (X[tr] - mu) / sd, (X[te] - mu) / sd
        sc_y = StandardScaler().fit(y[tr].reshape(-1, 1))
        ytr = sc_y.transform(y[tr].reshape(-1, 1)).ravel().astype(np.float32)
        if kind == "mlp":
            model = MLP(X.shape[1])
        elif kind == "cnn1":
            model = CNN1d(1)
        else:
            model = CNN1d(3)
        train_torch(model, Xtr, ytr, seed=seed_base + fold)
        model.eval()
        with torch.no_grad():
            pred = model(torch.tensor(Xte, dtype=torch.float32)).numpy()
        oof[te] = sc_y.inverse_transform(pred.reshape(-1, 1)).ravel()
    return r2_score(y, oof), oof


X21 = df[F21].to_numpy(dtype=np.float64)
X26 = df[F21 + NEW5].to_numpy(dtype=np.float64)
X1 = df[["hold_t"]].to_numpy(dtype=np.float64)
Xcnn1 = X_temp[:, None, :]
Xcnn3 = np.stack([X_temp, X_o2, X_spd], axis=1)

results = []
t0 = time.time()
for target in TARGETS:
    y = df[target].to_numpy(dtype=np.float64)
    r2a, _ = oof_rf(X1, y)
    r2b, _ = oof_rf(X21, y)
    r2c, _ = oof_rf(X26, y)
    r2d, _ = oof_torch("mlp", X26, y)
    r2e1, _ = oof_torch("cnn1", Xcnn1, y, seed_base=2000)
    r2e2, _ = oof_torch("cnn3", Xcnn3, y, seed_base=3000)
    for name, r2 in [("(a) RF hold_mean only", r2a),
                     ("(b) RF 21 features", r2b),
                     ("(c) RF 21+5 new", r2c),
                     ("(d) MLP 21+5 new", r2d),
                     ("(e1) CNN temp-only", r2e1),
                     ("(e2) CNN temp+o2+speed", r2e2)]:
        results.append({"model": name, "target": target, "r2": round(float(r2), 4)})
    print(f"{target}: a={r2a:.3f} b={r2b:.3f} c={r2c:.3f} "
          f"d={r2d:.3f} e1={r2e1:.3f} e2={r2e2:.3f}", flush=True)

res = pd.DataFrame(results)
res.to_csv("oof_results.csv", index=False)
print(f"\n[{time.time() - t0:.0f}s]")
print("\nMean OOF R^2 across the 4 targets:")
print(res.groupby("model")["r2"].mean().round(4).to_string())
print("\nPer-target table:")
print(res.pivot(index="target", columns="model", values="r2").round(3).to_string())

# Diagnostic: RF importances on the full data for the two Theta-driven targets
print("\nRF (c) feature importances, full-data fit (diagnostic only):")
for target in ["grain_size_nm", "pre_mill_d50_um"]:
    m = RandomForestRegressor(n_estimators=300, random_state=42, n_jobs=-1)
    m.fit(X26, df[target].to_numpy())
    imp = pd.Series(m.feature_importances_, index=F21 + NEW5).sort_values(ascending=False)
    print(f"--- {target} ---")
    print(imp.head(8).round(3).to_string())
