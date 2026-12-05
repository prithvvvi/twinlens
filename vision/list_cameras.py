"""Shows every camera the Mac can see, with a preview, so you know which is which.

Run:  python -m vision.list_cameras
Press any key to go to the next camera.
"""

import cv2

from common.camera import list_cameras, open_capture


def main():
    found = list_cameras()
    if not found:
        print("No camera names found. Trying numbers 0 to 4 instead.")
        found = [(i, f"camera {i}") for i in range(5)]

    for index, name in found:
        cap = open_capture(index)
        if not cap.isOpened():
            print(f"{index}: {name}  (wouldn't open)")
            continue
        for _ in range(20):  # let it warm up
            cap.read()
        ok, frame = cap.read()
        cap.release()
        if not ok:
            print(f"{index}: {name}  (no picture)")
            continue
        h, w = frame.shape[:2]
        print(f"{index}: {name}  ({w} x {h})")
        label = f"{index}: {name} - press any key"
        cv2.putText(frame, label, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
        cv2.imshow("cameras", frame)
        cv2.waitKey(0)
    cv2.destroyAllWindows()
    print("\nPut the right names (or numbers) into config/cameras.yaml")


if __name__ == "__main__":
    main()
