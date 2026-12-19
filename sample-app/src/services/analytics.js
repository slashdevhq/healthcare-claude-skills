const Mixpanel = require("mixpanel");

const mixpanel = Mixpanel.init(process.env.MIXPANEL_TOKEN);

function track(event, properties) {
  mixpanel.track(event, properties);
}

module.exports = { track };
