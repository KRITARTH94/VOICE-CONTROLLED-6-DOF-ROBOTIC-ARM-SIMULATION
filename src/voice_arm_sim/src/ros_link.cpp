// Gazebo plugin that sends the simulation clock and the true object positions to ROS, and keeps the
// simulation at real time.
//
// Why not the standard ros_gz_bridge?
//  - It repeats the clock at every 1 ms step. In this VM the messages between processes alone slowed
//    the simulation below real time. Here the clock is sent 50 times a second, from inside Gazebo.
//  - It drops the object names from Gazebo's pose message.
//
// Why not Gazebo's own speed control? It sleeps after every 1 ms step, and in this VM each sleep lasts
// about 0.3 ms too long. Here we sleep once every 10 ms until a fixed schedule, so a late wake-up is
// made up in the next steps.
#include <chrono>
#include <map>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#include <geometry_msgs/msg/transform_stamped.hpp>
#include <gz/plugin/Register.hh>
#include <gz/sim/EntityComponentManager.hh>
#include <gz/sim/System.hh>
#include <gz/sim/Util.hh>
#include <gz/sim/components/Model.hh>
#include <gz/sim/components/Name.hh>
#include <rclcpp/rclcpp.hpp>
#include <rosgraph_msgs/msg/clock.hpp>
#include <tf2_msgs/msg/tf_message.hpp>

namespace voice_arm_sim
{
constexpr int PACE_PERIOD_MS = 10;
constexpr int CLOCK_PERIOD_MS = 20;   // 50 Hz
constexpr int POSE_PERIOD_MS = 50;    // 20 Hz

// PreUpdate runs in Gazebo's main thread. PostUpdate would add a thread that wakes at every step.
class RosLink : public gz::sim::System,
                public gz::sim::ISystemConfigure,
                public gz::sim::ISystemPreUpdate
{
public:
  void Configure(
    const gz::sim::Entity &, const std::shared_ptr<const sdf::Element> & sdf,
    gz::sim::EntityComponentManager &, gz::sim::EventManager &) override
  {
    // The names to follow are listed in the world file as <object> elements.
    for (auto e = sdf->FindElement("object"); e; e = e->GetNextElement("object")) {
      names_.push_back(e->Get<std::string>());
    }
    if (!rclcpp::ok()) {
      rclcpp::init(0, nullptr, rclcpp::InitOptions(), rclcpp::SignalHandlerOptions::None);
    }
    node_ = std::make_shared<rclcpp::Node>("ros_link");
    clock_ = node_->create_publisher<rosgraph_msgs::msg::Clock>("/clock", 1);
    poses_ = node_->create_publisher<tf2_msgs::msg::TFMessage>("/object_poses", 10);
  }

  void PreUpdate(const gz::sim::UpdateInfo & info, gz::sim::EntityComponentManager & ecm) override
  {
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(info.simTime).count();
    if (info.paused || ms % PACE_PERIOD_MS != 0) {
      return;
    }
    hold_real_time(std::chrono::milliseconds(ms));
    // Poses are sent on their own schedule, so they need the time stamp as well.
    if (ms % CLOCK_PERIOD_MS != 0 && ms % POSE_PERIOD_MS != 0) {
      return;
    }
    rosgraph_msgs::msg::Clock now;
    now.clock.sec = static_cast<int32_t>(ms / 1000);
    now.clock.nanosec = static_cast<uint32_t>(ms % 1000) * 1000000u;
    if (ms % CLOCK_PERIOD_MS == 0) {
      clock_->publish(now);
    }
    if (ms % POSE_PERIOD_MS == 0) {
      publish_poses(now, ecm);
    }
  }

private:
  using WallClock = std::chrono::steady_clock;

  void hold_real_time(std::chrono::milliseconds sim_time)
  {
    const auto due = wall_start_ + sim_time;
    const auto now = WallClock::now();
    if (now < due && due - now < MAX_LAG) {
      std::this_thread::sleep_until(due);
    } else if (now - due > MAX_LAG || due > now) {
      wall_start_ = now - sim_time;     // too far off (start, pause, slow moment): begin a new schedule
    }
  }

  static constexpr std::chrono::milliseconds MAX_LAG{100};
  WallClock::time_point wall_start_{};

  void publish_poses(const rosgraph_msgs::msg::Clock & now, const gz::sim::EntityComponentManager & ecm)
  {
    tf2_msgs::msg::TFMessage message;
    for (const auto & name : names_) {
      auto & entity = entities_[name];
      if (entity == gz::sim::kNullEntity || !ecm.HasEntity(entity)) {   // not spawned yet, or removed
        entity = ecm.EntityByComponents(gz::sim::components::Model(), gz::sim::components::Name(name));
        if (entity == gz::sim::kNullEntity) {
          continue;
        }
      }
      const auto pose = gz::sim::worldPose(entity, ecm);
      geometry_msgs::msg::TransformStamped t;
      t.header.stamp = now.clock;
      t.header.frame_id = "world";
      t.child_frame_id = name;
      t.transform.translation.x = pose.Pos().X();
      t.transform.translation.y = pose.Pos().Y();
      t.transform.translation.z = pose.Pos().Z();
      t.transform.rotation.x = pose.Rot().X();
      t.transform.rotation.y = pose.Rot().Y();
      t.transform.rotation.z = pose.Rot().Z();
      t.transform.rotation.w = pose.Rot().W();
      message.transforms.push_back(t);
    }
    poses_->publish(message);
  }

  std::vector<std::string> names_;
  std::map<std::string, gz::sim::Entity> entities_;
  rclcpp::Node::SharedPtr node_;
  rclcpp::Publisher<rosgraph_msgs::msg::Clock>::SharedPtr clock_;
  rclcpp::Publisher<tf2_msgs::msg::TFMessage>::SharedPtr poses_;
};
}  // namespace voice_arm_sim

GZ_ADD_PLUGIN(
  voice_arm_sim::RosLink, gz::sim::System,
  voice_arm_sim::RosLink::ISystemConfigure, voice_arm_sim::RosLink::ISystemPreUpdate)
