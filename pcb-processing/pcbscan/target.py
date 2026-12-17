"""Geometry of target.pdf (A4, printed at 100%). Verified by detecting the PDF itself:
6 ArUco markers, dictionary DICT_4X4_50, ids 0-5, each 15 mm square (black border included).
Coordinates are millimetres, origin = top-left of the page, x right, y down, z = 0 on the paper.
"""
import numpy as np
import cv2

DICT = cv2.aruco.DICT_4X4_50
MARKER_MM = 15.0
# top-left corner of each marker on the page
MARKER_TL = {0: (20, 55), 1: (175, 55), 4: (20, 130), 5: (175, 130), 3: (20, 205), 2: (175, 205)}
# PCB sits between the columns: x 35..175, y 55..220
BOARD_ROI = (36.0, 50.0, 174.0, 222.0)  # x0,y0,x1,y1


def marker_corners(mid):
    """4x3 corners in TL,TR,BR,BL order (OpenCV order)."""
    x, y = MARKER_TL[mid]
    s = MARKER_MM
    return np.array([[x, y, 0], [x + s, y, 0], [x + s, y + s, 0], [x, y + s, 0]], np.float32)
