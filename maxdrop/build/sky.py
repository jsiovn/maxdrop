# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""How bright Blender's Sky Texture is: the strength that gives a World of it a wanted light on the ground.

    node, sky_type, notes = compat.sky_texture(tree, wanted, sun, turbidity, albedo)
    background strength = strength(sky_type, wanted_irradiance, height, turbidity, albedo)
    background strength = radiance * matching(sky_type, floors, height, turbidity)   # as bright as another sky

Measured in Cycles (docs/FORMAT.md, "Blender's Sky Texture, measured"): a white floor under a World of the node alone at
strength 1, as compat.sky_texture sets it, without the sun's disc. The numbers are the floor's horizontal irradiance in
W/m2, the mean of red, green and blue, by the sun's height in degrees. Between the rows they are interpolated linearly,
within 3.2 % of a render with the sun up (within 5 % for Hosek / Wilkie above turbidity 7), within 14 % below the
horizon; past the first and the last row that row counts. Preetham and Hosek / Wilkie are the same on 4.2, 4.5 and 5.2
and end at the horizon, as the helper's sun does for them. No bpy here: the tests run it in plain Python.
"""
import bisect
import math

HEIGHTS = (-5, -4, -3, -2, -1, 0, 1, 2, 3, 5, 7, 10, 15, 20, 30, 45, 60, 75, 90)
PHYSICAL = {  # by sky_type: the irradiance at HEIGHTS (Nishita: 4.2 and 4.5, the others: 5.2)
    "NISHITA": (0.02014, 0.06373, 0.1656, 0.3584, 0.6662, 1.107, 1.657, 2.24, 2.811, 3.857, 4.736, 5.783, 7.022, 7.87,
                8.949, 9.843, 10.34, 10.6, 10.68),
    "SINGLE_SCATTERING": (0.0202, 0.0639, 0.166, 0.3593, 0.668, 1.111, 1.662, 2.247, 2.821, 3.869, 4.752, 5.803,
                          7.046, 7.897, 8.976, 9.862, 10.34, 10.57, 10.62),
    "MULTIPLE_SCATTERING": (0.08172, 0.138, 0.2631, 0.5079, 0.9112, 1.474, 2.146, 2.877, 3.63, 5.103, 6.438, 8.092,
                            10.05, 11.42, 13.4, 15.48, 16.91, 17.77, 18.07),
}

DAY_HEIGHTS = (0, 1, 2, 3, 5, 7, 10, 15, 20, 30, 45, 60, 75, 80, 85, 90)
PREETHAM = {  # by turbidity: the irradiance at DAY_HEIGHTS
    2.0: (0.8874, 0.9189, 0.9506, 0.9824, 1.046, 1.11, 1.205, 1.354, 1.488, 1.684, 1.778, 1.708, 1.647, 1.675, 1.76,
          1.958),
    2.25: (0.7145, 0.7454, 0.7765, 0.8079, 0.8713, 0.9353, 1.031, 1.187, 1.333, 1.57, 1.749, 1.761, 1.762, 1.808,
           1.913, 2.136),
    2.5: (0.625, 0.6571, 0.6895, 0.7222, 0.7885, 0.8557, 0.9573, 1.125, 1.286, 1.562, 1.811, 1.884, 1.932, 1.993,
          2.116, 2.362),
    3.0: (0.5182, 0.5539, 0.5901, 0.6267, 0.701, 0.7766, 0.8918, 1.086, 1.276, 1.623, 1.99, 2.165, 2.291, 2.377,
          2.529, 2.81),
    4.0: (0.3944, 0.4383, 0.4827, 0.5275, 0.6187, 0.7115, 0.8535, 1.095, 1.338, 1.802, 2.36, 2.706, 2.958, 3.081,
          3.269, 3.586),
    5.0: (0.3119, 0.3637, 0.4161, 0.4689, 0.576, 0.685, 0.8514, 1.135, 1.422, 1.982, 2.697, 3.187, 3.547, 3.697,
          3.907, 4.235),
    7.0: (0.1907, 0.2574, 0.3246, 0.3922, 0.5287, 0.667, 0.8773, 1.235, 1.597, 2.314, 3.278, 4.005, 4.556, 4.753,
          4.999, 5.339),
    10.0: (0.05002, 0.1351, 0.2207, 0.3068, 0.4804, 0.656, 0.9227, 1.374, 1.831, 2.736, 3.974, 4.968, 5.792, 6.084,
           6.421, 6.841),
}
ALBEDOS = (0.0, 0.5, 1.0)
HOSEK_WILKIE = {  # by turbidity, a row for each ground albedo of ALBEDOS: the irradiance at DAY_HEIGHTS
    2.0: ((0.0308, 0.04249, 0.05407, 0.06452, 0.08257, 0.09764, 0.1161, 0.1394, 0.1568, 0.1802, 0.1975, 0.2045,
           0.2108, 0.2132, 0.2155, 0.2176),
          (0.03199, 0.04412, 0.05631, 0.06762, 0.0879, 0.1056, 0.1286, 0.1604, 0.1866, 0.2284, 0.2708, 0.2982, 0.3192,
           0.3248, 0.3291, 0.3316),
          (0.03318, 0.04574, 0.05852, 0.07068, 0.09316, 0.1135, 0.1411, 0.1811, 0.2162, 0.2753, 0.3403, 0.3846,
           0.4172, 0.4249, 0.4298, 0.431)),
    3.0: ((0.03013, 0.04254, 0.05539, 0.06714, 0.0875, 0.1045, 0.1255, 0.1527, 0.1736, 0.2032, 0.2254, 0.2324, 0.2377,
           0.2404, 0.2437, 0.2471),
          (0.03123, 0.04416, 0.05764, 0.07026, 0.09284, 0.1125, 0.138, 0.1734, 0.2032, 0.2516, 0.3008, 0.3302, 0.3515,
           0.3573, 0.362, 0.365),
          (0.03239, 0.04577, 0.05985, 0.07331, 0.09807, 0.1204, 0.1503, 0.194, 0.2325, 0.2984, 0.3702, 0.4158, 0.4471,
           0.4541, 0.4583, 0.4589)),
    4.0: ((0.02866, 0.04191, 0.05659, 0.07035, 0.09439, 0.1146, 0.1398, 0.1729, 0.1991, 0.238, 0.2699, 0.2798, 0.283,
           0.2849, 0.2879, 0.292),
          (0.02984, 0.04352, 0.05871, 0.07322, 0.09933, 0.1221, 0.1517, 0.1931, 0.2285, 0.2871, 0.3475, 0.3806,
           0.3986, 0.4027, 0.4059, 0.4082),
          (0.03115, 0.04512, 0.06082, 0.07606, 0.1042, 0.1295, 0.1635, 0.2132, 0.2575, 0.3342, 0.4168, 0.4653, 0.4953,
           0.5019, 0.5061, 0.5074)),
    5.0: ((0.02733, 0.04089, 0.05713, 0.07267, 0.1, 0.1232, 0.1522, 0.1911, 0.2228, 0.2717, 0.3142, 0.3282, 0.332,
           0.3342, 0.3376, 0.3426),
          (0.02848, 0.04252, 0.05914, 0.0753, 0.1045, 0.1301, 0.1635, 0.2109, 0.252, 0.3214, 0.3943, 0.4337, 0.4517,
           0.4546, 0.4566, 0.4578),
          (0.02968, 0.04411, 0.06114, 0.07795, 0.1091, 0.137, 0.1747, 0.2304, 0.2808, 0.3687, 0.4638, 0.5185, 0.5476,
           0.5527, 0.5555, 0.5565)),
    6.0: ((0.02652, 0.04018, 0.05729, 0.07385, 0.1032, 0.128, 0.1594, 0.202, 0.2373, 0.2936, 0.3457, 0.3645, 0.3651,
           0.3642, 0.3633, 0.3628),
          (0.02768, 0.04174, 0.05912, 0.0762, 0.1072, 0.1345, 0.1701, 0.2211, 0.266, 0.3437, 0.4293, 0.4769, 0.4919,
           0.4902, 0.4852, 0.477),
          (0.02899, 0.04333, 0.06103, 0.07868, 0.1115, 0.1411, 0.181, 0.2404, 0.2945, 0.3906, 0.4971, 0.5566, 0.5824,
           0.5844, 0.5834, 0.5803)),
    7.0: ((0.02546, 0.03896, 0.057, 0.07479, 0.1066, 0.1337, 0.1684, 0.2158, 0.2561, 0.3246, 0.396, 0.4223, 0.419,
           0.4163, 0.4145, 0.4141),
          (0.02668, 0.04057, 0.0587, 0.0768, 0.1099, 0.1391, 0.1777, 0.2336, 0.2838, 0.3747, 0.4807, 0.5362, 0.5466,
           0.5429, 0.5368, 0.5286),
          (0.02786, 0.04212, 0.06048, 0.07905, 0.1138, 0.1454, 0.1883, 0.2526, 0.3122, 0.4218, 0.5482, 0.6175, 0.6389,
           0.6369, 0.6306, 0.6202)),
    8.0: ((0.02423, 0.03722, 0.05593, 0.07487, 0.1092, 0.1389, 0.1773, 0.2312, 0.2782, 0.3648, 0.4711, 0.5174, 0.505,
           0.4938, 0.4813, 0.4684),
          (0.02556, 0.03881, 0.05742, 0.07639, 0.1115, 0.1428, 0.1849, 0.2469, 0.3042, 0.414, 0.5547, 0.6284, 0.63,
           0.6193, 0.6044, 0.5858),
          (0.02668, 0.04029, 0.05894, 0.0782, 0.1147, 0.1483, 0.1947, 0.2654, 0.3326, 0.4628, 0.6256, 0.7116, 0.7245,
           0.7162, 0.7015, 0.6797)),
    9.0: ((0.02311, 0.03504, 0.05357, 0.07311, 0.1092, 0.1407, 0.1821, 0.2426, 0.2991, 0.4134, 0.5782, 0.6638, 0.6385,
           0.6136, 0.5844, 0.5529),
          (0.02442, 0.03645, 0.05471, 0.0741, 0.1107, 0.1436, 0.1884, 0.2569, 0.3231, 0.4595, 0.6563, 0.7651, 0.7571,
           0.7362, 0.7086, 0.6745),
          (0.02573, 0.03785, 0.05587, 0.07523, 0.1127, 0.1476, 0.1963, 0.2733, 0.3499, 0.5103, 0.7332, 0.8498, 0.8482,
           0.8281, 0.7974, 0.7538)),
    10.0: ((0.02214, 0.03228, 0.0486, 0.0669, 0.1028, 0.1359, 0.1812, 0.2513, 0.3196, 0.4638, 0.7061, 0.8679, 0.8279,
           0.7791, 0.723, 0.6645),
          (0.02327, 0.03319, 0.04887, 0.0667, 0.1027, 0.1371, 0.186, 0.2642, 0.3419, 0.5071, 0.782, 0.9665, 0.9382,
           0.8934, 0.8416, 0.7873),
          (0.02437, 0.03449, 0.05, 0.06781, 0.1046, 0.1406, 0.1928, 0.278, 0.3641, 0.5491, 0.8474, 1.036, 1.01,
           0.9685, 0.9209, 0.8706)),
}


def _at(x, points, values):
    """values, one for each of the rising points, at x: linear in between, the first or the last one past the ends."""
    if x <= points[0]:
        return values[0]
    if x >= points[-1]:
        return values[-1]
    i = bisect.bisect_right(points, x)
    part = (x - points[i - 1]) / (points[i] - points[i - 1])
    return values[i - 1] + part * (values[i] - values[i - 1])


def irradiance(sky_type, height, turbidity=2.5, albedo=0.2):
    """W/m2 on the ground under the sky at strength 1, the sun height degrees up. sky_type: the one compat.sky_texture
    used, not the one asked for (another name is a KeyError); turbidity and albedo: as given to it (the physical skies
    have neither, Preetham no albedo)."""
    if sky_type in PHYSICAL:
        return _at(height, HEIGHTS, PHYSICAL[sky_type])
    if sky_type == "PREETHAM":
        return _at(turbidity, tuple(PREETHAM), [_at(height, DAY_HEIGHTS, row) for row in PREETHAM.values()])
    if sky_type != "HOSEK_WILKIE":
        raise KeyError(sky_type)
    return _at(turbidity, tuple(HOSEK_WILKIE), [_at(albedo, ALBEDOS, [_at(height, DAY_HEIGHTS, row) for row in rows])
                                                for rows in HOSEK_WILKIE.values()])


def strength(sky_type, wanted, height, turbidity=2.5, albedo=0.2):
    """The strength at which the sky gives the ground wanted W/m2 (the mean of red, green and blue)."""
    return wanted / irradiance(sky_type, height, turbidity, albedo)


def matching(sky_type, floors, height, turbidity=2.5):
    """The strength at which the sky lights the ground as another renderer's, for a radiance of 1 W/m2/sr: floors
    {turbidity: ((height, pixel), ...)}, all rising, is a white floor under the other sky at the default ground albedo
    of irradiance(), 1 under a white environment (of radiance R, which gives the ground pi R W/m2); one pair when it is
    the same from that height up.

    Between two heights with the sun up, and between turbidities, the strength is interpolated, not the light: the two
    skies change alike. Below the horizon they do not, and the light falls by orders of magnitude: its logarithm is
    interpolated. Past the first and the last height that one's strength counts, so a sky whose sun sinks lower fades as
    Blender's does. How near V-Ray's floors that comes: docs/FORMAT.md, "The World MaxDrop makes"."""
    return _at(turbidity, tuple(floors), [_matching(sky_type, rows, height, t) for t, rows in floors.items()])


def _matching(sky_type, rows, height, turbidity):
    heights = [h for h, _pixel in rows]
    if len(rows) == 1:
        return strength(sky_type, math.pi * rows[0][1], max(height, heights[0]), turbidity)
    if heights[0] < height < 0:
        light = math.pi * math.exp(_at(height, heights, [math.log(pixel) for _h, pixel in rows]))
        return strength(sky_type, light, height, turbidity)
    return _at(height, heights, [strength(sky_type, math.pi * pixel, h, turbidity) for h, pixel in rows])
