"""Second batch of controlled cases. Written after the checks were frozen, run once, and
not used to change anything. SYNTHETIC DATA. (Same author as the checks, so this guards
against overfitting to the first batch, not against shared blind spots.)"""
H = '''import numpy as np, pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.datasets import make_classification
Z, t = make_classification(n_samples=500, n_features=15, n_informative=4, flip_y=0.2, random_state=3)
'''
E = '\nprint("accuracy:", round(result, 3))\n'
ERR = {
 "preprocessing_before_split": H + '''
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
def load():
    pca = PCA(5)
    return pca.fit_transform(Z), t
inputs, target = load()
Xa, Xb, ya, yb = train_test_split(inputs, target, test_size=100, random_state=1)
result = RandomForestClassifier(50, random_state=0).fit(Xa, ya).score(Xb, yb)''' + E,
 "preprocessing_before_split#2": H + '''
from sklearn.impute import SimpleImputer
from sklearn.svm import SVC
frame = pd.DataFrame(Z).mask(np.random.default_rng(0).random(Z.shape) < 0.1)
frame[frame.columns] = SimpleImputer().fit_transform(frame)
Xa, Xb, ya, yb = train_test_split(frame, t, random_state=1)
result = SVC().fit(Xa, ya).score(Xb, yb)''' + E,
 "tuned_on_test": H + '''
from sklearn.ensemble import RandomForestClassifier
Xa, Xb, ya, yb = train_test_split(Z, t, random_state=1)
table = {d: RandomForestClassifier(30, max_depth=d, random_state=0).fit(Xa, ya).score(Xb, yb) for d in (1, 2, 4, 8, 16)}
result = max(table.values())''' + E,
 "tuned_on_test#2": H + '''
from sklearn.svm import SVC
Xa, Xb, ya, yb = train_test_split(Z, t, random_state=1)
history = []
c = 0.01
while c < 200:
    history.append((np.mean(SVC(C=c).fit(Xa, ya).predict(Xb) == yb), c)); c *= 4
result = max(history)[0]''' + E,
 "trained_on_test": H + '''
from sklearn.neighbors import KNeighborsClassifier
Xa, Xb, ya, yb = train_test_split(Z, t, random_state=1)
pool = pd.concat([pd.DataFrame(Xa), pd.DataFrame(Xb)[:60]]); lab = np.r_[ya, yb[:60]]
result = KNeighborsClassifier(3).fit(pool.values, lab).score(Xb, yb)''' + E,
 "duplicates_across_split": H + '''
from sklearn.ensemble import ExtraTreesClassifier
rare = np.flatnonzero(t == 1)
Z2, t2 = np.vstack([Z] + [Z[rare]] * 3), np.concatenate([t] + [t[rare]] * 3)
Xa, Xb, ya, yb = train_test_split(Z2, t2, random_state=1)
result = ExtraTreesClassifier(50, random_state=0).fit(Xa, ya).score(Xb, yb)''' + E,
 "scored_on_training_data": H + '''
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import f1_score
g = GradientBoostingClassifier(random_state=0); g.fit(Z, t)
result = f1_score(t, g.predict(Z))''' + E,
 "target_leakage": H + '''
from sklearn.linear_model import LogisticRegression
d = pd.DataFrame(Z).add_prefix("v"); d["label"] = t; d["discharge_flag"] = np.where(t == 1, 9, 4)
Xa, Xb, ya, yb = train_test_split(d[[c for c in d if c != "label"]], d["label"], random_state=1)
result = LogisticRegression(max_iter=500).fit(Xa, ya).score(Xb, yb)''' + E,
 "temporal_leakage": H + '''
from sklearn.linear_model import Ridge
log = pd.DataFrame(Z); log["timestamp"] = pd.date_range("2023-01-01", periods=500, freq="h"); log["next"] = log[0].shift(-1).fillna(0)
Xa, Xb, ya, yb = train_test_split(log.drop(columns=["timestamp", "next"]), log["next"], random_state=1)
result = Ridge().fit(Xa, ya).score(Xb, yb)''' + E,
 "group_overlap": H + '''
from sklearn.ensemble import RandomForestClassifier
patient = np.repeat(np.arange(50), 10)
Z = Z + np.random.default_rng(0).normal(size=(50, 15))[patient] * 3; t = (patient % 2)
Xa, Xb, ya, yb = train_test_split(Z, t, random_state=1)
result = RandomForestClassifier(50, random_state=0).fit(Xa, ya).score(Xb, yb)''' + E,
}
OK = {
 "gridsearch_on_train": H + '''
from sklearn.model_selection import GridSearchCV
from sklearn.svm import SVC
Xa, Xb, ya, yb = train_test_split(Z, t, random_state=1)
g = GridSearchCV(SVC(), {"C": [0.1, 1, 10]}).fit(Xa, ya)
result = g.score(Xb, yb)''' + E,
 "two_planned_models": H + '''
from sklearn.svm import SVC
from sklearn.linear_model import LogisticRegression
Xa, Xb, ya, yb = train_test_split(Z, t, random_state=1)
for m in (SVC(), LogisticRegression()):
    result = m.fit(Xa, ya).score(Xb, yb)
    print(type(m).__name__, result)''' + E,
 "three_way_split": H + '''
from sklearn.preprocessing import MinMaxScaler
from sklearn.neighbors import KNeighborsClassifier
Xt, Xb, yt, yb = train_test_split(Z, t, random_state=1)
Xa, Xv, ya, yv = train_test_split(Xt, yt, random_state=2)
s = MinMaxScaler().fit(Xa)
k = max((1, 5, 9, 15), key=lambda k: KNeighborsClassifier(k).fit(s.transform(Xa), ya).score(s.transform(Xv), yv))
result = KNeighborsClassifier(k).fit(s.transform(Xa), ya).score(s.transform(Xb), yb)''' + E,
 "log_transform_first": H + '''
from sklearn.linear_model import LogisticRegression
W = np.sign(Z) * np.log1p(np.abs(Z))     # row by row, nothing is estimated
Xa, Xb, ya, yb = train_test_split(W, t, random_state=1)
result = LogisticRegression().fit(Xa, ya).score(Xb, yb)''' + E,
 "training_score_also_shown": H + '''
from sklearn.tree import DecisionTreeClassifier
Xa, Xb, ya, yb = train_test_split(Z, t, random_state=1)
m = DecisionTreeClassifier(max_depth=3).fit(Xa, ya)
print("train", m.score(Xa, ya)); result = m.score(Xb, yb)''' + E,
 "nested_cv": H + '''
from sklearn.model_selection import GridSearchCV, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
result = cross_val_score(GridSearchCV(make_pipeline(StandardScaler(), SVC()), {"svc__C": [0.1, 1, 10]}), Z, t).mean()''' + E,
}


def cases():
    for k, v in ERR.items():
        yield k.replace("#", "_") + "__fresh", k.split("#")[0], "script", v
    for k, v in OK.items():
        yield "clean__" + k, None, "script", v
