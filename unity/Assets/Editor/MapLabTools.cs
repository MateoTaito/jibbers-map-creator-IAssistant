using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEditor;
using UnityEditor.SceneManagement;
using Jibbers.MapTools;

namespace MapLab.EditorTools
{
    /// <summary>
    /// Imports the generated base .jbrmap with the official fun.jibbers.map-tools
    /// MapImporter and persists the runtime-created TerrainData, material and mask
    /// textures as real assets so the scene survives save/reopen.
    /// </summary>
    public static class MapLabTools
    {
        const string GeneratedDir = "Assets/MapLab/Generated";

        public static void RoundTrip()
        {
            var sourceFile = System.Environment.GetEnvironmentVariable("JBR_SOURCE");
            var mapId = Path.GetFileNameWithoutExtension(sourceFile);
            if (!System.Text.RegularExpressions.Regex.IsMatch(mapId, @"^[a-zA-Z0-9_-]{1,36}$"))
                throw new InvalidDataException("ID de mapa inválido");
            if (Directory.Exists(GeneratedDir) || File.Exists($"Assets/Scenes/{mapId}_base.unity"))
                throw new IOException("Usa una copia limpia del proyecto");
            ImportBase(mapId, sourceFile);
            // Reopen from disk: a valid in-memory preview is not enough if prefab
            // overrides or the texture references were lost on save.
            EditorSceneManager.OpenScene($"Assets/Scenes/{mapId}_base.unity");
            var exporter = Object.FindFirstObjectByType<MapExporter>();
            if (!exporter || !exporter.GetComponentInChildren<TerrainCollider>() ||
                !exporter.GetComponentInChildren<MapSpawnPoint>())
                throw new InvalidDataException("Falta terreno o salida al reabrir");
            string checkDir = System.Environment.GetEnvironmentVariable("JBR_EXPORT");
            if (!string.IsNullOrEmpty(checkDir))
            {
                exporter.enableLogs = true;
                exporter.enableBreakdown = true;
                exporter.Export(Path.GetFullPath(checkDir) + Path.DirectorySeparatorChar);
            }
            EditorApplication.Exit(0);
        }

        static void ImportBase(string mapId, string sourceFile)
        {
            if (!File.Exists(sourceFile))
            {
                throw new FileNotFoundException("No se encontró el mapa base", sourceFile);
            }

            Material terrainMat = AssetDatabase.LoadAssetAtPath<Material>(
                "Packages/fun.jibbers.map-tools/Materials/SnowTerrain.mat");
            if (terrainMat == null)
            {
                foreach (var guid in AssetDatabase.FindAssets("SnowTerrain t:Material",
                             new[] { "Packages/fun.jibbers.map-tools" }))
                {
                    terrainMat = AssetDatabase.LoadAssetAtPath<Material>(AssetDatabase.GUIDToAssetPath(guid));
                    if (terrainMat != null) break;
                }
            }
            if (terrainMat == null)
            {
                throw new FileNotFoundException("No se encontró SnowTerrain.mat en fun.jibbers.map-tools.");
            }

            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var root = new GameObject("MapLab_Map");
            var importer = root.AddComponent<MapImporter>();

            var so = new SerializedObject(importer);
            var pMap = so.FindProperty("mapFileName");
            if (pMap != null) pMap.stringValue = mapId;
            var pMat = so.FindProperty("material");
            if (pMat != null) pMat.objectReferenceValue = terrainMat;
            // Leave the custom-object templates null: MapImporter then builds
            // materials with the dedicated Custom/CustomObjectLit shader instead
            // of inheriting the snow-terrain shader.
            var pCustom = so.FindProperty("customObjectMaterial");
            if (pCustom != null) pCustom.objectReferenceValue = null;
            var pCustomUnlit = so.FindProperty("customObjectUnlitMaterial");
            if (pCustomUnlit != null) pCustomUnlit.objectReferenceValue = null;
            so.ApplyModifiedPropertiesWithoutUndo();

            Undo.RegisterCreatedObjectUndo(root, "Import MapLab Base");
            var serializer = new JsonSerializer();
            serializer.Begin(false, File.ReadAllText(sourceFile));
            var map = new MapData();
            map.Serialize(serializer);
            serializer.Close();
            if (map.id != mapId) throw new InvalidDataException("ID y nombre de archivo distintos");
            importer.SpawnMap(map);

            if (root.transform.childCount == 0)
            {
                throw new InvalidDataException("La importación no creó objetos. Revisa la consola.");
            }

            {
                // Jibbers derives speed and direction from each spawn vector.
                // Keep every terminal editable as forward velocity + km/h in Unity.
                foreach (var spawn in root.GetComponentsInChildren<MapSpawnPoint>())
                {
                    float speed = spawn.velocity.magnitude;
                    if (speed > 0.01f)
                    {
                        spawn.forwardVelocity = true;
                        spawn.speedKmh = speed * 3.6f;
                        EditorUtility.SetDirty(spawn);
                    }
                }
            }

            foreach (var lift in root.GetComponentsInChildren<LiftSetup>())
                PrefabUtility.RecordPrefabInstancePropertyModifications(lift);
            foreach (var obj in root.GetComponentsInChildren<MapObject>())
            {
                PrefabUtility.RecordPrefabInstancePropertyModifications(obj.transform);
                PrefabUtility.RecordPrefabInstancePropertyModifications(obj);
            }
            PersistImportedAssets(root, mapId);

            // Simple editing light (outside the map root, so it never gets exported).
            var lightGo = new GameObject("Directional Light (editor only)");
            var light = lightGo.AddComponent<Light>();
            light.type = LightType.Directional;
            light.intensity = 1.15f;
            light.color = new Color(1f, 0.96f, 0.88f);
            lightGo.transform.rotation = Quaternion.Euler(48f, -35f, 0f);

            Directory.CreateDirectory("Assets/Scenes");
            string scenePath = "Assets/Scenes/" + mapId + "_base.unity";
            if (!EditorSceneManager.SaveScene(scene, scenePath))
                throw new IOException("No se pudo guardar " + scenePath);
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            Selection.activeGameObject = root;
            SceneView.lastActiveSceneView?.FrameSelected();

            Debug.Log("[MapLab] Base importada y guardada en " + scenePath +
                ". Haz File > Save As y guarda una copia como Assets/Scenes/MapLab.unity para trabajar sin pisar la base.");
            if (!Application.isBatchMode)
            {
                EditorUtility.DisplayDialog(
                    "MapLab",
                    "Base importada y guardada en:\n" + scenePath +
                    "\n\nHaz File > Save As y guarda una copia como Assets/Scenes/MapLab.unity para editar sin pisar la base.",
                    "OK");
            }
        }

        static void PersistImportedAssets(GameObject root, string mapId)
        {
            Directory.CreateDirectory(GeneratedDir);
            AssetDatabase.Refresh();

            var exporter = root.GetComponent<MapExporter>();
            var terrains = root.GetComponentsInChildren<Terrain>(true);

            foreach (var terrain in terrains)
            {
                string safeName = Sanitize(terrain.gameObject.name);

                // TerrainData is created in memory by MapImporter; save it as a real asset.
                TerrainData td = terrain.terrainData;
                if (td != null && !AssetDatabase.Contains(td))
                {
                    td.name = safeName + "_TerrainData";
                    string tdPath = AssetDatabase.GenerateUniqueAssetPath(
                        GeneratedDir + "/" + mapId + "_" + safeName + "_TerrainData.asset");
                    AssetDatabase.CreateAsset(td, tdPath);
                    terrain.terrainData = td;
                }

                // Material created by MapImporter is a runtime copy; save it too.
                // IMPORTANT: persist the mask textures FIRST, then assign them back to the
                // material and only then save the material asset. Saving the material while
                // its textures are still runtime-created objects drops those references.
                Material mat = terrain.materialTemplate;
                Texture2D mask = mat != null ? mat.GetTexture("_SnowMask") as Texture2D : null;
                Texture2D mask2 = mat != null && mat.HasProperty("_SnowMask2")
                    ? mat.GetTexture("_SnowMask2") as Texture2D : null;
                mask = PersistTexture(mask, mapId + "_" + safeName + "_SnowMask");
                mask2 = PersistTexture(mask2, mapId + "_" + safeName + "_SnowMask2");

                if (mat != null)
                {
                    if (mask != null) mat.SetTexture("_SnowMask", mask);
                    if (mask2 != null) mat.SetTexture("_SnowMask2", mask2);
                    if (!AssetDatabase.Contains(mat))
                    {
                        mat.name = safeName + "_SnowTerrain";
                        string matPath = AssetDatabase.GenerateUniqueAssetPath(
                            GeneratedDir + "/" + mapId + "_" + safeName + "_SnowTerrain.mat");
                        AssetDatabase.CreateAsset(mat, matPath);
                        terrain.materialTemplate = mat;
                    }
                    EditorUtility.SetDirty(mat);
                }

                if (exporter != null && exporter.chunks != null)
                {
                    foreach (var chunk in exporter.chunks)
                    {
                        if (chunk == null || chunk.terrain != terrain) continue;
                        if (mask != null) chunk.snowMask = mask;
                        if (mask2 != null) chunk.snowMask2 = mask2;
                        if (chunk.mapObjectContainer == null)
                        {
                            var objects = terrain.transform.Find("MapObjects");
                            if (objects != null) chunk.mapObjectContainer = objects;
                        }
                        EditorUtility.SetDirty(chunk.mapObjectContainer);
                    }
                    EditorUtility.SetDirty(exporter);
                }
                EditorUtility.SetDirty(terrain);
            }
            PersistCustomObjectAssets(root, mapId);
            AssetDatabase.SaveAssets();
        }

        static void PersistCustomObjectAssets(GameObject root, string mapId)
        {
            var meshes = new HashSet<Mesh>();
            var materials = new HashSet<Material>();
            foreach (var obj in root.GetComponentsInChildren<CustomMapObject>(true))
            {
                foreach (var mf in obj.GetComponentsInChildren<MeshFilter>(true))
                {
                    var mesh = mf.sharedMesh;
                    if (mesh == null || AssetDatabase.Contains(mesh) || !meshes.Add(mesh)) continue;
                    string assetPath;
                    if (mesh.name.StartsWith("MapLab/Generated/") && !mesh.name.Contains(".."))
                        assetPath = "Assets/" + mesh.name + ".asset";
                    else
                        assetPath = GeneratedDir + "/" + mapId + "_" + Sanitize(mesh.name) + ".asset";
                    assetPath = AssetDatabase.GenerateUniqueAssetPath(assetPath);
                    AssetDatabase.CreateAsset(mesh, assetPath);
                    EditorUtility.SetDirty(mesh);
                }
                foreach (var mr in obj.GetComponentsInChildren<MeshRenderer>(true))
                {
                    var mats = mr.sharedMaterials;
                    for (int i = 0; i < mats.Length; i++)
                    {
                        var mat = mats[i];
                        if (mat == null) continue;
                        // Persist every texture FIRST and point the material at the
                        // persisted asset; otherwise the material loses its maps.
                        foreach (string prop in new[] { "_BaseMap", "_MetallicMap", "_RoughnessMap", "_NormalMap", "_EmissionMap" })
                        {
                            if (!mat.HasProperty(prop)) continue;
                            var tex = mat.GetTexture(prop) as Texture2D;
                            var saved = PersistCustomTexture(tex, mapId);
                            if (saved != null && saved != tex) mat.SetTexture(prop, saved);
                        }
                        if (materials.Add(mat) && !AssetDatabase.Contains(mat))
                        {
                            mat.name = mapId + "_Material_" + materials.Count.ToString("D3");
                            string matPath = AssetDatabase.GenerateUniqueAssetPath(
                                GeneratedDir + "/" + mat.name + ".mat");
                            AssetDatabase.CreateAsset(mat, matPath);
                            EditorUtility.SetDirty(mat);
                        }
                    }
                    mr.sharedMaterials = mats;
                    EditorUtility.SetDirty(mr);
                }
            }
        }

        static Texture2D PersistCustomTexture(Texture2D tex, string mapId)
        {
            if (tex == null) return null;
            if (AssetDatabase.Contains(tex)) return tex;
            // Persist facade textures as real PNG assets with an sRGB TextureImporter
            // (not raw .asset Texture2D) so the map exporter keeps encoding="png",
            // linear=false, mipmaps=true and the original texture key/path.
            string key = tex.name;
            string assetPath;
            if (key.StartsWith("MapLab/Generated/") && !key.Contains(".."))
                assetPath = "Assets/" + key + ".png";
            else
                assetPath = GeneratedDir + "/" + mapId + "_" + Sanitize(key) + ".png";
            string dir = Path.GetDirectoryName(assetPath);
            if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
            File.WriteAllBytes(assetPath, tex.EncodeToPNG());
            AssetDatabase.ImportAsset(assetPath,
                ImportAssetOptions.ForceSynchronousImport | ImportAssetOptions.ForceUpdate);
            var importer = AssetImporter.GetAtPath(assetPath) as TextureImporter;
            if (importer != null)
            {
                importer.textureType = TextureImporterType.Default;
                importer.npotScale = TextureImporterNPOTScale.None;
                importer.sRGBTexture = true;
                importer.mipmapEnabled = true;
                importer.isReadable = true;
                importer.alphaIsTransparency = false;
                importer.wrapMode = TextureWrapMode.Repeat;
                importer.filterMode = FilterMode.Bilinear;
                importer.textureCompression = TextureImporterCompression.Uncompressed;
                importer.SaveAndReimport();
            }
            AssetDatabase.ImportAsset(assetPath,
                ImportAssetOptions.ForceSynchronousImport | ImportAssetOptions.ForceUpdate);
            var saved = AssetDatabase.LoadAssetAtPath<Texture2D>(assetPath);
            if (saved == null)
                throw new InvalidDataException("No se pudo persistir la textura " + assetPath);
            return saved;
        }

        static Texture2D PersistTexture(Texture2D tex, string baseName)
        {
            if (tex == null) return null;
            if (AssetDatabase.Contains(tex)) return tex;
            tex.name = baseName;
            // A 4096 RGBA mask serialized as YAML exceeds GitHub's file limit.
            if (tex.width >= 2048)
            {
                string png = AssetDatabase.GenerateUniqueAssetPath(GeneratedDir + "/" + baseName + ".png");
                File.WriteAllBytes(png, tex.EncodeToPNG());
                AssetDatabase.ImportAsset(png, ImportAssetOptions.ForceSynchronousImport);
                var importer = (TextureImporter)AssetImporter.GetAtPath(png);
                importer.maxTextureSize = 4096;
                importer.sRGBTexture = false;
                importer.isReadable = true;
                importer.mipmapEnabled = tex.mipmapCount > 1;
                importer.wrapMode = tex.wrapMode;
                importer.filterMode = tex.filterMode;
                importer.textureCompression = TextureImporterCompression.Uncompressed;
                importer.SaveAndReimport();
                return AssetDatabase.LoadAssetAtPath<Texture2D>(png);
            }
            string path = AssetDatabase.GenerateUniqueAssetPath(GeneratedDir + "/" + baseName + ".asset");
            AssetDatabase.CreateAsset(tex, path);
            return tex;
        }

        static string Sanitize(string s)
        {
            foreach (char c in Path.GetInvalidFileNameChars())
                s = s.Replace(c, '_');
            return s.Replace(' ', '_');
        }
    }
}
