// Example: device parameter configuration (device_config)
// - Request topic : lixel/application/request/device_config   (DeviceConfigRequest)
// - Response topic: lixel/application/response/device_config  (DeviceConfigResponse)
// Sets the device time and time zone. Optional fields that are not set are not sent.
// To switch the main storage as well, call req.mutable_main_storage_config()->set_storage_type(n)
// (0 built-in, 1 TF card, 2 USB disk).
// Power-on auto start (Lixel K2, L2Pro and L3): --auto-startup 1 turns it on, 0 restores the
// default and get queries it. With --auto-startup only that request is sent, not the time.
// The same as python/example/usage/device_config.py.
#include <cstdint>
#include <ctime>
#include <string>

#include "common.h"
#include "openapi/aiot_msgs.pb.h"

namespace pbm = ::openapi::aiot_msgs;
using lixel_examples::Args;

int main(int argc, char** argv) {
  Args args("device parameter configuration");
  args.AddOption("tz", "Asia/Shanghai", "time zone");
  args.AddOption("auto-startup", "",
                 "power-on auto start: 1 on, 0 default, get query (sent without the time)");
  args.Parse(argc, argv);

  pbm::DeviceConfigRequest req;
  pbm::DeviceConfigResponse rsp;
  const std::string auto_startup = args.Str("auto-startup");
  if (auto_startup.empty()) {
    req.mutable_time_config()->set_time_secs(static_cast<std::int64_t>(std::time(nullptr)));
    req.mutable_time_config()->set_time_zone(args.Str("tz"));
  } else if (auto_startup == "get") {
    req.set_command_type(pbm::DeviceConfigRequest::CT_GET_SYSTEM_CONFIG);
  } else if (auto_startup == "0" || auto_startup == "1") {
    req.mutable_system_config()->set_auto_startup(auto_startup == "1" ? 1 : 0);
  } else {
    lixel_examples::BadValue("auto-startup", auto_startup);
  }
  return lixel_examples::RunRequest(args, "lixel/application/request/device_config", req,
                                    "lixel/application/response/device_config", &rsp,
                                    "DeviceConfigResponse");
}
