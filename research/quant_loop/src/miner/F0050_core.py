"""F-0050 … F-0054 共用: 「支撑 / 阻力区被反复测试」的状态机。纯函数, 不读数据。

P[i] = 09:30 + i 分钟那一刻的价格 (i = 0..390; underlying_1m 口径: T 行 = T 时刻的价)。只用到 i 为止的价格。
side = +1: 低点区 (测试后做多); side = −1: 高点区 (镜像, 做空)。内部 y = side · ln P, 一律按「低点」处理。
单位 u_i = sqrt(15) · sqrt(mean(r_1..r_i ^2)), r = 1 分钟对数收益 (当日开盘以来, 只到 i); i < 15 时无定义。
B_i = C_B · u_i (反弹确认), δ_i = C_D · u_i (区的半宽)。
状态:  L (锚), frozen (锚是否已被一次 ≥B 的反弹确认), armed (上次测试 / 形成之后是否已反弹 ≥ B), k (已发生的回踩次数)。
  未 frozen: y < L → L = y (跟随运行低点)。
  frozen:    y < L − δ → 破位: 该段结束, L = y, k = 0, frozen = armed = False。
  未 armed 且 y ≥ L + B → armed = True, frozen = True。
  armed 且 y ≤ L + δ (且未破位) → 一次回踩: 与上次回踩相隔 ≥ MERGE 分钟则 k += 1 并记事件; 否则并入上一次 (不计数)。两种情况都 armed = False。
k = 回踩次数 (L 的形成不算; 第一次回到区内 k = 1; 「触碰次数」= k + 1)。
"""
import numpy as np

C_B, C_D, MERGE, UMIN = None, None, 5, 15      # C_B / C_D 由 11-25 案例定标后写死在 F0050_events.py


def unit(P):
    r = np.diff(np.log(P)); r = np.where(np.isfinite(r), r, 0.0)
    u = np.full(len(P), np.nan); cs = np.cumsum(r ** 2)
    idx = np.arange(1, len(P)); u[1:] = np.sqrt(15 * cs / idx); u[:UMIN] = np.nan
    return u


def run(P, side, c_b, c_d, merge=MERGE):
    """返回 (events, episodes)。events: dict(i, k, L, iL, B, d, peak, since_prev); episodes: dict(L, iL, i_frozen, kmax, i_break, tests=[i..])。"""
    y = side * np.log(P); u = unit(P); n = len(P)
    L, iL, frozen, armed, k, last, peak = y[0], 0, False, False, 0, -999, y[0]
    ev, eps, cur = [], [], None
    for i in range(1, n):
        if not np.isfinite(y[i]): continue
        B, d = (c_b * u[i], c_d * u[i]) if np.isfinite(u[i]) else (np.nan, np.nan)
        if not frozen:
            if y[i] < L: L, iL, peak = y[i], i, y[i]
        elif y[i] < L - d:                                   # 破位
            cur['i_break'] = i; eps.append(cur); cur = None
            L, iL, frozen, armed, k, last, peak = y[i], i, False, False, 0, -999, y[i]
            continue
        if not np.isfinite(B): continue
        peak = max(peak, y[i])
        if not armed:
            if y[i] >= L + B:
                armed = True
                if not frozen:
                    frozen = True; cur = dict(L=L, iL=iL, i_frozen=i, kmax=0, i_break=None, tests=[], B0=B)
        elif y[i] <= L + d:
            if i - last >= merge:
                k += 1; cur['kmax'] = k; cur['tests'].append(i)
                ev.append(dict(i=i, k=k, L=L, iL=iL, B=B, d=d, peak=peak, since_prev=(i - last if last > 0 else -1)))
            last = i; armed = False; peak = y[i]
    if cur is not None: eps.append(cur)
    return ev, eps
