#!/usr/bin/env python3
# coding: utf-8
from pathlib import Path
import time

import Arm_Lib
import cv2 as cv
import rospy

from garbage_grap_move import garbage_grap_move
from arm_info.srv import kinemarics, kinemaricsRequest, kinemaricsResponse

from yolov5_detector import YoloV5Detector


class garbage_identify:
    def __init__(self):
        labels_path = Path(__file__).resolve().parent / "model_data" / "garbage.txt"
        self.class_names = labels_path.read_text(encoding="utf-8").splitlines()
        self.detector = YoloV5Detector(len(self.class_names))
        self.arm = Arm_Lib.Arm_Device()
        self.xy = [90, 135]
        self.grap_move = garbage_grap_move()
        self.client = rospy.ServiceProxy("get_kinemarics", kinemarics)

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
        '''
        执行抓取函数
        :param msg: {name:pos,...}
        '''
        if xy != None: self.xy = xy
        if len(msg) != 0:
            self.arm.Arm_Buzzer_On(1)
            time.sleep(0.5)
        # print("msg : ",msg)
        for index, name in enumerate(msg):
            try:
                # 此处ROS反解通讯,获取各关节旋转角度
                joints = self.server_joint(msg[name])
                # print(joints)
                # 调取移动函数
                self.grap_move.arm_run(str(name), joints)
            except Exception:
                print("sqaure_pos empty")
        # 初始位置
        joints_0 = [self.xy[0], self.xy[1], 0, 0, 90, 30]
        # 移动至初始位置
        self.arm.Arm_serial_servo_write6_array(joints_0, 1000)
        time.sleep(1)

    def server_joint(self, posxy):
        '''
        发布位置请求,获取关节旋转角度
        :param posxy: 位置点x,y坐标
        :return: 每个关节旋转角度
        '''
        # 等待server端启动
        self.client.wait_for_service()
        # 创建消息包
        request = kinemaricsRequest()
        request.tar_x = posxy[0]
        request.tar_y = posxy[1]
        request.kin_name = "ik"
        try:
            response = self.client.call(request)
            if isinstance(response, kinemaricsResponse):
                # 获取反解的响应结果
                joints = [0, 0, 0, 0, 0]
                joints[0] = response.joint1
                joints[1] = response.joint2
                joints[2] = response.joint3
                joints[3] = response.joint4
                joints[4] = response.joint5
                # 角度调整
                if joints[2] < 0:
                    joints[1] += joints[2] / 2
                    joints[3] += joints[2] * 3 / 4
                    joints[2] = 0
                # print joints
                return joints
        except Exception:
            rospy.loginfo("arg error")


