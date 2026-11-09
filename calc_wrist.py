import numpy as np

def_left = np.array([[-0.908814, -0.168661, -0.381588],
                     [-0.204026,  0.977482,  0.053877],
                     [-0.363909, -0.126818,  0.922761]])

def_right = np.array([[-0.992238, -0.116133, -0.044456],
                      [-0.115079,  0.993026, -0.025602],
                      [-0.047120,  0.020287,  0.998683]])

R_yaw_right = np.array([[ 0, 0, -1],
                        [ 0, 1,  0],
                        [ 1, 0,  0]])

R_yaw_left = np.array([[ 0, 0,  1],
                       [ 0, 1,  0],
                       [-1, 0,  0]])

res_left = R_yaw_left @ def_left
res_right = R_yaw_right @ def_right

print("Left:")
print(", ".join(f"{x:.6f}f" for x in res_left.flatten()))
print("Right:")
print(", ".join(f"{x:.6f}f" for x in res_right.flatten()))
