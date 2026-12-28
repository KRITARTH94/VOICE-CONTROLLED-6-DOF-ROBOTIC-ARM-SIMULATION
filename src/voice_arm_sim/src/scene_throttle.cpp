// Gazebo plugin that runs the standard SceneBroadcaster, but only 30 times a second.
//
// The broadcaster tells the Gazebo window what moved. It is meant to do that 60 times a second, but it
// sends the scene at once whenever a component was removed. Driving joints with gz_ros2_control
// removes one at every 1 ms step, so the window received up to 1000 messages a second and the
// simulation dropped to half speed.
#include <chrono>
#include <memory>

#include <gz/plugin/Register.hh>
#include <gz/sim/EntityComponentManager.hh>
#include <gz/sim/System.hh>
#include <gz/sim/SystemLoader.hh>
#include <gz/sim/SystemPluginPtr.hh>
#include <sdf/Plugin.hh>

namespace voice_arm_sim
{
class SceneThrottle : public gz::sim::System,
                      public gz::sim::ISystemConfigure,
                      public gz::sim::ISystemPostUpdate
{
public:
  void Configure(
    const gz::sim::Entity & world, const std::shared_ptr<const sdf::Element> & sdf,
    gz::sim::EntityComponentManager & ecm, gz::sim::EventManager & events) override
  {
    const sdf::Plugin plugin(
      "gz-sim-scene-broadcaster-system", "gz::sim::systems::SceneBroadcaster");
    auto loaded = loader_.LoadPlugin(plugin);
    if (!loaded) {
      gzerr << "SceneBroadcaster could not be loaded: the window will stay empty\n";
      return;
    }
    broadcaster_ = *loaded;
    if (auto * configure = broadcaster_->QueryInterface<gz::sim::ISystemConfigure>()) {
      configure->Configure(world, sdf, ecm, events);
    }
    post_update_ = broadcaster_->QueryInterface<gz::sim::ISystemPostUpdate>();
  }

  void PostUpdate(
    const gz::sim::UpdateInfo & info, const gz::sim::EntityComponentManager & ecm) override
  {
    // Added and removed objects are only marked during one step, so those always go through.
    const bool must_send = info.paused || ecm.HasNewEntities() ||
      ecm.HasEntitiesMarkedForRemoval() || ecm.HasOneTimeComponentChanges();
    const auto now = std::chrono::steady_clock::now();
    if (post_update_ && (must_send || now - last_ >= std::chrono::milliseconds(33))) {
      last_ = now;
      post_update_->PostUpdate(info, ecm);
    }
  }

private:
  gz::sim::SystemLoader loader_;
  gz::sim::SystemPluginPtr broadcaster_;
  gz::sim::ISystemPostUpdate * post_update_{nullptr};
  std::chrono::steady_clock::time_point last_{};
};
}  // namespace voice_arm_sim

GZ_ADD_PLUGIN(
  voice_arm_sim::SceneThrottle, gz::sim::System,
  voice_arm_sim::SceneThrottle::ISystemConfigure, voice_arm_sim::SceneThrottle::ISystemPostUpdate)
