using UnrealBuildTool;

public class 我的项目Target : TargetRules
{
	public 我的项目Target(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("OWGame");
	}
}
