#!/usr/bin/env python3
# coding: utf-8
from pathlib import Path
import time

import Arm_Lib
import cv2 as cv
import rospy

from garbage_grap_move import garbage_grap_move
from dofbot_info.srv import kinemarics, kinemaricsRequest, kinemaricsResponse
import sys

detector_source = Path(__file__).resolve().parents[3] / "vision_ws" / "src" / "arm_garbage_identify"
sys.path.insert(0, str(detector_source))

from yolov5_detector import YoloV5Detector


class garbage_identify:
    def __init__(self):
        labels_path = Path(__file__).resolve().parent / "model_data" / "garbage.txt"
        self.class_names = labels_path.read_text(encoding="utf-8").splitlines()
        self.detector = YoloV5Detector(len(self.class_names))
        self.arm = Arm_Lib.Arm_Device()
        self.xy = [90, 135]
        self.grap_move = garbage_grap_move()
        rospy.init_node('dofbot_ros_arm', anonymous=True)
        self.client = rospy.ServiceProxy("dofbot_kinemarics", kinemarics)

    def detect_image(self, image):
        msg = {}
        for class_id, score, left, top, right, bottom in self.detector.detect(image):
            name = self.class_names[class_id]
            cv.rectangle(image, (left, top), (right, bottom), (0, 200, 255), 2)
            cv.putText(image, "{}: {:.2f}".format(name, score),
                       (left, max(16, top - 5)), cv.FONT_HERSHEY_SIMPLEX, 0.5,
                       (0, 200, 255), 1)
            if name not in msg:
                x = (left + right) / 2
                y = (top + bottom) / 2
                msg[name] = (round((x - 320) / 4000, 5),
                             round((480 - y) / 3000 * 0.8 + 0.19, 5))
        return image, msg

    def garbage_run(self, img):
        image = cv.resize(img, (640, 480))
        try:
            return self.detect_image(image)
        except (OSError, ValueError, cv.error) as error:
            rospy.logwarn_throttle(5, "YOLOv5 inference unavailable: {}".format(error))
            cv.putText(image, "YOLOv5 model unavailable", (10, 30),
                       cv.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            return image, {}

    def garbage_grap(self, msg, xy=None):
        if xy != None: self.xy = xy
        if len(msg) != 0:
            self.arm.Arm_Buzzer_On(1)
            time.sleep(0.5)
        # print("msg : ",msg)
        for index, name in enumerate(msg):
            try:
                joints = self.server_joint(msg[name])
                # print(joints)

                self.grap_move.arm_run(str(name), joints)
            except Exception:
                print("sqaure_pos empty")

        joints_0 = [self.xy[0], self.xy[1], 0, 0, 90, 30]

        self.arm.Arm_serial_servo_write6_array(joints_0, 1000)
        time.sleep(1)

    def server_joint(self, posxy):
        self.client.wait_for_service()
        request = kinemaricsRequest()
        request.tar_x = posxy[0]
        request.tar_y = posxy[1]
        request.kin_name = "ik"
        try:
            response = self.client.call(request)
            if isinstance(response, kinemaricsResponse):
                joints = [0, 0, 0, 0, 0]
                joints[0] = response.joint1
                joints[1] = response.joint2
                joints[2] = response.joint3
                joints[3] = response.joint4
                joints[4] = response.joint5

                if joints[2] < 0:
                    joints[1] += joints[2] / 2
                    joints[3] += joints[2] * 3 / 4
                    joints[2] = 0
                # print joints
                return joints
        except Exception:
            rospy.loginfo("arg error")


