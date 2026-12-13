using UnrealBuildTool;

public class 我的项目EditorTarget : TargetRules
{
	public 我的项目EditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("OWGame");
	}
}
