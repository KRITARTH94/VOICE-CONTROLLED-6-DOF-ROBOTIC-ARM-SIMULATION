cmake_minimum_required(VERSION 3.20)
project(voice_arm_sim CXX)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(rosgraph_msgs REQUIRED)
find_package(tf2_msgs REQUIRED)
find_package(gz_plugin_vendor REQUIRED)
find_package(gz-plugin REQUIRED COMPONENTS register)
find_package(gz_sim_vendor REQUIRED)
find_package(gz-sim REQUIRED)

add_library(voice_arm_ros_link SHARED src/ros_link.cpp)
target_link_libraries(voice_arm_ros_link PRIVATE
  gz-plugin::register gz-sim::gz-sim rclcpp::rclcpp
  ${geometry_msgs_TARGETS} ${rosgraph_msgs_TARGETS} ${tf2_msgs_TARGETS})

add_library(voice_arm_scene_throttle SHARED src/scene_throttle.cpp)
target_link_libraries(voice_arm_scene_throttle PRIVATE gz-plugin::register gz-sim::gz-sim)

install(TARGETS voice_arm_ros_link voice_arm_scene_throttle LIBRARY DESTINATION lib)
install(DIRECTORY worlds config launch DESTINATION share/${PROJECT_NAME})
ament_package()
